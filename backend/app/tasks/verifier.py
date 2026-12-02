"""Result verification and aggregation engine for ComputeShare."""

import hashlib
import json
import math
from typing import Any, Dict, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.locks import cluster_lock
from app.core.security import utc_now
from app.models.models import (
    ComputationalTask,
    TaskAssignment,
    TaskChunk,
    TaskResult,
    WorkerNode,
)
from app.scheduler.scheduler import schedule_pending_chunks
from app.services.activity import log_activity
from app.tasks.compute_engine import (
    aggregate_task_results,
    compute_checksum,
    execute_chunk_locally,
    validate_chunk_result_structure,
)
from app.services.ws_manager import fire_and_forget_broadcast


def _should_recompute_chunk(chunk: TaskChunk, worker: WorkerNode) -> bool:
    """Decide whether to independently recompute a chunk on the coordinator."""
    settings = get_settings()
    if chunk.chunk_index == 0 or chunk.retry_count > 0 or worker.reliability_score < 0.9:
        return True
    # Deterministic spot check based on chunk ID hash & configured spot-check rate
    digest_int = int(hashlib.sha256(chunk.id.encode("utf-8")).hexdigest()[:8], 16)
    ratio = (digest_int % 1000) / 1000.0
    return ratio < settings.VERIFICATION_SPOT_CHECK_RATE


def _results_match(task_type: str, submitted: Dict[str, Any], expected: Dict[str, Any]) -> Tuple[bool, str]:
    """Compare submitted worker result against coordinator recomputation."""
    if task_type == "summation":
        ok = (
            str(submitted.get("partial_sum_str")) == str(expected.get("partial_sum_str"))
            and int(submitted.get("partial_sum_mod", -1)) == int(expected.get("partial_sum_mod", -2))
        )
        return ok, "Exact summation match" if ok else "Summation mismatch against recomputation"

    if task_type == "prime_count":
        ok = (
            int(submitted.get("prime_count", -1)) == int(expected.get("prime_count", -2))
            and int(submitted.get("prime_sum_mod", -1)) == int(expected.get("prime_sum_mod", -2))
            and submitted.get("largest_prime") == expected.get("largest_prime")
        )
        return ok, "Exact prime count and checksum match" if ok else "Prime count mismatch against recomputation"

    if task_type == "matrix_multiply":
        if str(submitted.get("row_digest")) != str(expected.get("row_digest")):
            return False, "Matrix row digest mismatch against recomputation"
        frob_diff = abs(float(submitted.get("frobenius_norm_sq", 0.0)) - float(expected.get("frobenius_norm_sq", 0.0)))
        if frob_diff > 1e-2:
            return False, f"Matrix Frobenius norm mismatch (diff={frob_diff})"
        return True, "Matrix row digest and norm verified"

    if task_type == "numerical_simulation":
        sim_type = expected.get("simulation_type")
        if sim_type == "monte_carlo_pi":
            ok = (
                int(submitted.get("hits", -1)) == int(expected.get("hits", -2))
                and int(submitted.get("samples", -1)) == int(expected.get("samples", -2))
            )
            return ok, "Monte Carlo deterministic sample match" if ok else "Monte Carlo hits mismatch"
        diff = abs(float(submitted.get("integral_value", 0.0)) - float(expected.get("integral_value", 0.0)))
        ok = math.isfinite(diff) and diff <= 1e-4
        return ok, "Numerical integration match" if ok else f"Integral value mismatch (diff={diff})"

    return False, "Unsupported task type during verification"


def _sync_task_and_worker_counts(db: Session, task: ComputationalTask, worker: WorkerNode) -> None:
    """Recompute task and worker counters directly from authoritative DB rows."""
    db.flush()
    worker.active_chunks_count = (
        db.query(TaskChunk)
        .filter(
            TaskChunk.assigned_worker_id == worker.id,
            TaskChunk.status.in_(("assigned", "running")),
        )
        .count()
    )
    if worker.active_chunks_count == 0 and worker.status == "busy":
        worker.status = "idle"
    elif worker.active_chunks_count > 0 and worker.status != "offline":
        worker.status = "busy"

    task.completed_chunks = (
        db.query(TaskChunk)
        .filter(TaskChunk.task_id == task.id, TaskChunk.status == "completed")
        .count()
    )
    task.failed_chunks = (
        db.query(TaskChunk)
        .filter(TaskChunk.task_id == task.id, TaskChunk.status == "failed")
        .count()
    )
    task.verified_chunks = (
        db.query(TaskResult)
        .filter(TaskResult.task_id == task.id, TaskResult.verification_status == "verified")
        .count()
    )
    task.rejected_chunks = (
        db.query(TaskResult)
        .filter(TaskResult.task_id == task.id, TaskResult.verification_status == "rejected")
        .count()
    )
    task.progress_percent = round((task.completed_chunks / max(1, task.total_chunks)) * 100.0, 2)


def process_chunk_submission(
    db: Session,
    worker: WorkerNode,
    chunk_id: str,
    task_id: str,
    submitted_result: Dict[str, Any],
    execution_time_ms: float,
    reported_status: str = "completed",
    error_message: str | None = None,
) -> Dict[str, Any]:
    """Validate, verify, persist, and aggregate a worker chunk submission."""
    with cluster_lock:
        db.expire_all()
        worker = db.query(WorkerNode).filter(WorkerNode.id == worker.id).first()
        if not worker:
            raise ValueError("Worker not found")
        return _process_chunk_submission_locked(
            db, worker, chunk_id, task_id, submitted_result, execution_time_ms, reported_status, error_message
        )


def _process_chunk_submission_locked(
    db: Session,
    worker: WorkerNode,
    chunk_id: str,
    task_id: str,
    submitted_result: Dict[str, Any],
    execution_time_ms: float,
    reported_status: str = "completed",
    error_message: str | None = None,
) -> Dict[str, Any]:
    now = utc_now()
    chunk = db.query(TaskChunk).filter(TaskChunk.id == chunk_id).first()
    if not chunk:
        raise ValueError("Chunk not found")
    if chunk.task_id != task_id:
        raise ValueError("Task ID does not match chunk")

    task = db.query(ComputationalTask).filter(ComputationalTask.id == task_id).first()
    if not task:
        raise ValueError("Task not found")

    if task.status == "cancelled":
        return {"accepted": False, "verification_status": "rejected", "reason": "Task was cancelled"}

    # Detect duplicate submission for an already-completed chunk
    existing_verified = (
        db.query(TaskResult)
        .filter(TaskResult.chunk_id == chunk.id, TaskResult.verification_status == "verified")
        .first()
    )
    if chunk.status == "completed" or existing_verified is not None:
        dup_record = TaskResult(
            task_id=task.id,
            chunk_id=chunk.id,
            worker_id=worker.id,
            result_json=json.dumps(submitted_result, default=str),
            result_checksum=compute_checksum(submitted_result),
            execution_time_ms=execution_time_ms,
            verification_status="rejected",
            verification_method="duplicate_detection",
            recomputed_match=None,
            verification_notes="Duplicate submission rejected; chunk already completed and verified.",
            is_duplicate=True,
            submitted_at=now,
            verified_at=now,
        )
        db.add(dup_record)
        db.flush()
        task.rejected_chunks = (
            db.query(TaskResult)
            .filter(TaskResult.task_id == task.id, TaskResult.verification_status == "rejected")
            .count()
        )
        log_activity(
            db,
            event_type="verification_rejected",
            message=f"Rejected duplicate result for chunk #{chunk.chunk_index} ({chunk.id}) from {worker.device_name}",
            severity="warning",
            actor_type="verifier",
            actor_id="result-verifier",
            target_id=task.id,
            details={"chunk_id": chunk.id, "worker_id": worker.id, "reason": "duplicate"},
        )
        db.commit()
        return {
            "accepted": False,
            "is_duplicate": True,
            "verification_status": "rejected",
            "reason": "Duplicate submission rejected",
        }

    # Check worker authorization for this chunk
    if chunk.assigned_worker_id != worker.id:
        raise PermissionError("Worker is not currently assigned to this chunk")

    # Release worker active slot
    worker.active_chunks_count = max(0, worker.active_chunks_count - 1)
    if worker.active_chunks_count == 0 and worker.status == "busy":
        worker.status = "idle"

    active_assignment = (
        db.query(TaskAssignment)
        .filter(
            TaskAssignment.chunk_id == chunk.id,
            TaskAssignment.worker_id == worker.id,
            TaskAssignment.status == "active",
        )
        .order_by(TaskAssignment.assigned_at.desc())
        .first()
    )

    # Handle explicit worker execution failure
    if reported_status == "failed":
        worker.failed_chunks_count += 1
        worker.reliability_score = round(max(0.1, worker.reliability_score - 0.1), 3)
        if active_assignment:
            active_assignment.status = "failed_execution"
        chunk.retry_count += 1
        chunk.assigned_worker_id = None
        if chunk.retry_count < chunk.max_retries:
            chunk.status = "pending"
            _sync_task_and_worker_counts(db, task, worker)
            log_activity(
                db,
                event_type="failure_recovery",
                message=f"Worker {worker.device_name} reported error on chunk #{chunk.chunk_index}; re-queuing (retry {chunk.retry_count}/{chunk.max_retries})",
                severity="warning",
                actor_type="recovery",
                actor_id="failure-recovery",
                target_id=task.id,
                details={"chunk_id": chunk.id, "worker_id": worker.id, "error": error_message},
            )
            db.commit()
            schedule_pending_chunks(db, task.id)
        else:
            chunk.status = "failed"
            task.status = "failed"
            task.error_message = error_message or "Chunk exceeded maximum retries"
            _sync_task_and_worker_counts(db, task, worker)
            db.commit()
        return {"accepted": False, "verification_status": "rejected", "reason": error_message or "Worker execution failed"}

    payload = json.loads(chunk.payload_json)

    # 1. Structural & bounds validation
    valid_struct, struct_msg = validate_chunk_result_structure(task.task_type, payload, submitted_result)
    if not valid_struct:
        return _reject_invalid_result(
            db, task, chunk, worker, active_assignment, submitted_result, execution_time_ms,
            method="schema_and_bounds", notes=struct_msg, recomputed_match=None
        )

    # 2. Independent spot-check recomputation
    method = "schema_and_bounds"
    recomputed_match = None
    notes = struct_msg
    if _should_recompute_chunk(chunk, worker):
        method = "independent_recomputation"
        expected = execute_chunk_locally(task.task_type, payload)
        matched, match_msg = _results_match(task.task_type, submitted_result, expected)
        recomputed_match = matched
        notes = match_msg
        if not matched:
            return _reject_invalid_result(
                db, task, chunk, worker, active_assignment, submitted_result, execution_time_ms,
                method=method, notes=match_msg, recomputed_match=False
            )

    # Passed verification!
    result_record = TaskResult(
        task_id=task.id,
        chunk_id=chunk.id,
        worker_id=worker.id,
        result_json=json.dumps(submitted_result, default=str),
        result_checksum=compute_checksum(submitted_result),
        execution_time_ms=round(execution_time_ms, 3),
        verification_status="verified",
        verification_method=method,
        recomputed_match=recomputed_match,
        verification_notes=notes,
        is_duplicate=False,
        submitted_at=now,
        verified_at=now,
    )
    db.add(result_record)

    chunk.status = "completed"
    chunk.execution_time_ms = round(execution_time_ms, 3)
    chunk.completed_at = now

    if active_assignment:
        active_assignment.status = "completed"

    worker.completed_chunks_count += 1
    worker.reliability_score = round(min(1.0, worker.reliability_score + 0.02), 3)

    _sync_task_and_worker_counts(db, task, worker)

    log_activity(
        db,
        event_type="verification_verified",
        message=f"Verified chunk #{chunk.chunk_index} ({method}) from {worker.device_name} in {execution_time_ms:.1f} ms",
        severity="success",
        actor_type="verifier",
        actor_id="result-verifier",
        target_id=task.id,
        details={
            "chunk_id": chunk.id,
            "worker_id": worker.id,
            "method": method,
            "recomputed_match": recomputed_match,
        },
    )

    # Check if entire task is complete
    if task.completed_chunks >= task.total_chunks and task.status != "completed":
        _finalize_task(db, task)

    db.commit()

    # Dispatch any remaining pending chunks right away
    schedule_pending_chunks(db, task.id)

    fire_and_forget_broadcast(
        "task_updated",
        {
            "task_id": task.id,
            "status": task.status,
            "completed_chunks": task.completed_chunks,
            "total_chunks": task.total_chunks,
            "progress_percent": task.progress_percent,
        },
        channels=("dashboard", "tasks"),
    )

    return {
        "accepted": True,
        "verification_status": "verified",
        "verification_method": method,
        "recomputed_match": recomputed_match,
        "notes": notes,
        "task_status": task.status,
    }


def _reject_invalid_result(
    db: Session,
    task: ComputationalTask,
    chunk: TaskChunk,
    worker: WorkerNode,
    active_assignment: TaskAssignment | None,
    submitted_result: Dict[str, Any],
    execution_time_ms: float,
    method: str,
    notes: str,
    recomputed_match: bool | None,
) -> Dict[str, Any]:
    now = utc_now()
    rejected_rec = TaskResult(
        task_id=task.id,
        chunk_id=chunk.id,
        worker_id=worker.id,
        result_json=json.dumps(submitted_result, default=str),
        result_checksum=compute_checksum(submitted_result),
        execution_time_ms=round(execution_time_ms, 3),
        verification_status="rejected",
        verification_method=method,
        recomputed_match=recomputed_match,
        verification_notes=notes,
        is_duplicate=False,
        submitted_at=now,
        verified_at=now,
    )
    db.add(rejected_rec)

    if active_assignment:
        active_assignment.status = "rejected_verification"

    worker.rejected_chunks_count += 1
    worker.reliability_score = round(max(0.1, worker.reliability_score - 0.25), 3)

    chunk.retry_count += 1
    chunk.assigned_worker_id = None

    if chunk.retry_count < chunk.max_retries:
        chunk.status = "pending"
    else:
        chunk.status = "failed"
        task.status = "failed"
        task.error_message = f"Chunk #{chunk.chunk_index} failed verification after max retries: {notes}"

    _sync_task_and_worker_counts(db, task, worker)

    log_activity(
        db,
        event_type="verification_rejected",
        message=f"REJECTED result for chunk #{chunk.chunk_index} from {worker.device_name}: {notes}",
        severity="error",
        actor_type="verifier",
        actor_id="result-verifier",
        target_id=task.id,
        details={
            "chunk_id": chunk.id,
            "worker_id": worker.id,
            "method": method,
            "notes": notes,
            "requeued": chunk.status == "pending",
        },
    )
    db.commit()

    if chunk.status == "pending":
        schedule_pending_chunks(db, task.id)

    fire_and_forget_broadcast(
        "verification_rejected",
        {"task_id": task.id, "chunk_id": chunk.id, "worker_id": worker.id, "notes": notes},
        channels=("dashboard", "tasks"),
    )

    return {
        "accepted": False,
        "verification_status": "rejected",
        "verification_method": method,
        "recomputed_match": recomputed_match,
        "notes": notes,
    }


def _finalize_task(db: Session, task: ComputationalTask) -> None:
    now = utc_now()
    params = json.loads(task.parameters_json)
    verified_results = (
        db.query(TaskResult)
        .filter(
            TaskResult.task_id == task.id,
            TaskResult.verification_status == "verified",
        )
        .all()
    )
    chunk_outputs = [json.loads(r.result_json) for r in verified_results]
    final_output = aggregate_task_results(task.task_type, params, chunk_outputs)

    recomputed_count = sum(1 for r in verified_results if r.recomputed_match is True)
    summary = {
        "total_results_verified": len(verified_results),
        "independently_recomputed": recomputed_count,
        "rejected_attempts": task.rejected_chunks,
        "final_checksum": final_output.get("result_checksum"),
    }

    task.final_result_json = json.dumps(final_output, default=str)
    task.verification_summary_json = json.dumps(summary)
    task.status = "completed"
    task.progress_percent = 100.0
    task.completed_at = now
    origin = task.started_at or task.created_at
    task.execution_time_ms = round(max(1.0, (now - origin).total_seconds() * 1000.0), 3)

    log_activity(
        db,
        event_type="task_completed",
        message=f"Task '{task.title}' ({task.id}) completed across {task.total_chunks} verified chunks in {task.execution_time_ms:.1f} ms",
        severity="success",
        actor_type="system",
        actor_id="coordinator",
        target_id=task.id,
        details=summary,
    )
