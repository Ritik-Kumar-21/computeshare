"""Modular weighted task scheduler for ComputeShare."""

from datetime import timedelta
import json
import threading
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.locks import cluster_lock
from app.core.security import utc_now
from app.models.models import ComputationalTask, TaskAssignment, TaskChunk, WorkerNode
from app.services.activity import log_activity
from app.services.ws_manager import fire_and_forget_broadcast


# Mutable runtime weights initialized from Settings
_runtime_weights = {
    "cpu": get_settings().SCHEDULER_WEIGHT_CPU,
    "memory": get_settings().SCHEDULER_WEIGHT_MEMORY,
    "load": get_settings().SCHEDULER_WEIGHT_LOAD,
    "reliability": get_settings().SCHEDULER_WEIGHT_RELIABILITY,
}


def get_scheduler_weights() -> Dict[str, float]:
    return dict(_runtime_weights)


def set_scheduler_weights(cpu: float, memory: float, load: float, reliability: float) -> Dict[str, float]:
    total = cpu + memory + load + reliability
    if total <= 0:
        raise ValueError("Sum of scheduler weights must be positive")
    _runtime_weights["cpu"] = round(cpu / total, 4)
    _runtime_weights["memory"] = round(memory / total, 4)
    _runtime_weights["load"] = round(load / total, 4)
    _runtime_weights["reliability"] = round(reliability / total, 4)
    return get_scheduler_weights()


def check_worker_eligibility(
    worker: WorkerNode,
    min_memory_mb: float = 64.0,
    excluded_worker_ids: Optional[set[str]] = None,
) -> Tuple[bool, str]:
    """Verify whether a worker node is currently eligible to receive compute chunks."""
    settings = get_settings()
    if excluded_worker_ids and worker.id in excluded_worker_ids:
        return False, "Excluded from retry after prior failure/rejection"
    if worker.status not in ("online", "idle", "busy"):
        return False, f"Worker status is '{worker.status}'"

    cutoff = utc_now() - timedelta(seconds=settings.HEARTBEAT_TIMEOUT_SECONDS)
    if worker.last_heartbeat_at < cutoff:
        return False, "Heartbeat timeout exceeded"

    if worker.active_chunks_count >= worker.max_concurrent_chunks:
        return False, f"At max concurrent chunk capacity ({worker.active_chunks_count}/{worker.max_concurrent_chunks})"

    if worker.cpu_utilization >= 95.0:
        return False, f"CPU saturated ({worker.cpu_utilization:.1f}%)"

    if worker.available_memory_mb < min_memory_mb:
        return False, f"Insufficient free memory ({worker.available_memory_mb:.0f} MB < {min_memory_mb:.0f} MB)"

    if worker.reliability_score < 0.25:
        return False, f"Reliability score below threshold ({worker.reliability_score:.2f})"

    return True, "Eligible"


def score_worker_for_chunk(
    worker: WorkerNode,
    max_pool_mem_mb: float,
    max_pool_cores: int,
    chunk_cost: float = 1.0,
) -> Tuple[float, Dict[str, Any], str]:
    """Compute transparent weighted suitability score and reasoning for a worker."""
    weights = get_scheduler_weights()

    # 1. CPU Availability + Core Capacity Factor
    cpu_headroom = max(0.0, (100.0 - worker.cpu_utilization) / 100.0)
    core_ratio = worker.cpu_cores / max(1, max_pool_cores)
    # High-cost chunks value core count more strongly
    core_bonus_blend = 0.55 + 0.45 * min(1.0, chunk_cost / 2.0)
    cpu_component = cpu_headroom * ((1.0 - 0.4 * core_bonus_blend) + (0.4 * core_bonus_blend) * core_ratio)
    cpu_component = max(0.0, min(1.0, cpu_component))

    # 2. Memory Availability Factor
    mem_component = max(0.0, min(1.0, worker.available_memory_mb / max(256.0, max_pool_mem_mb)))

    # 3. Current Workload & Comm Overhead Factor
    load_ratio = worker.active_chunks_count / max(1, worker.max_concurrent_chunks)
    load_component = max(0.0, 1.0 - load_ratio)

    # 4. Connectivity & Historical Reliability Factor
    age_sec = max(0.0, (utc_now() - worker.last_heartbeat_at).total_seconds())
    timeout = max(1, get_settings().HEARTBEAT_TIMEOUT_SECONDS)
    freshness = max(0.0, 1.0 - (age_sec / timeout) * 0.5)
    reliability_component = max(0.0, min(1.0, worker.reliability_score * 0.8 + freshness * 0.2))

    weighted_cpu = weights["cpu"] * cpu_component
    weighted_mem = weights["memory"] * mem_component
    weighted_load = weights["load"] * load_component
    weighted_rel = weights["reliability"] * reliability_component

    total_score = round(weighted_cpu + weighted_mem + weighted_load + weighted_rel, 4)

    breakdown = {
        "weights": weights,
        "raw": {
            "cpu_component": round(cpu_component, 4),
            "memory_component": round(mem_component, 4),
            "load_component": round(load_component, 4),
            "reliability_component": round(reliability_component, 4),
        },
        "weighted": {
            "cpu": round(weighted_cpu, 4),
            "memory": round(weighted_mem, 4),
            "load": round(weighted_load, 4),
            "reliability": round(weighted_rel, 4),
        },
        "metrics": {
            "cpu_cores": worker.cpu_cores,
            "cpu_utilization": round(worker.cpu_utilization, 1),
            "available_memory_mb": round(worker.available_memory_mb, 1),
            "active_chunks": worker.active_chunks_count,
            "max_concurrent_chunks": worker.max_concurrent_chunks,
            "reliability_score": round(worker.reliability_score, 3),
        },
        "total_score": total_score,
    }

    reason = (
        f"Selected {worker.device_name} (score {total_score:.3f}): "
        f"{worker.cpu_cores} cores @ {worker.cpu_utilization:.1f}% CPU (+{weighted_cpu:.3f}), "
        f"{worker.available_memory_mb:.0f} MB free RAM (+{weighted_mem:.3f}), "
        f"{worker.active_chunks_count}/{worker.max_concurrent_chunks} active chunks (+{weighted_load:.3f}), "
        f"reliability {worker.reliability_score:.2f} (+{weighted_rel:.3f})."
    )
    return total_score, breakdown, reason


def evaluate_cluster_scores(db: Session) -> List[Dict[str, Any]]:
    """Evaluate eligibility and scores across all registered workers for UI inspection."""
    workers = db.query(WorkerNode).order_by(WorkerNode.registered_at.asc()).all()
    if not workers:
        return []

    max_mem = max((w.available_memory_mb for w in workers), default=1024.0)
    max_cores = max((w.cpu_cores for w in workers), default=4)

    evaluations: List[Dict[str, Any]] = []
    for w in workers:
        eligible, eligibility_reason = check_worker_eligibility(w)
        score, breakdown, reason = score_worker_for_chunk(w, max_mem, max_cores, chunk_cost=1.0)
        evaluations.append({
            "worker_id": w.id,
            "device_name": w.device_name,
            "status": w.status,
            "eligible": eligible,
            "eligibility_reason": eligibility_reason,
            "score": score if eligible else 0.0,
            "potential_score": score,
            "breakdown": breakdown,
            "reason": reason if eligible else f"Ineligible: {eligibility_reason}",
            "completed_chunks_count": w.completed_chunks_count,
            "failed_chunks_count": w.failed_chunks_count,
        })

    evaluations.sort(key=lambda item: (item["eligible"], item["score"]), reverse=True)
    return evaluations


def schedule_pending_chunks(db: Session, task_id: Optional[str] = None) -> int:
    """Assign pending chunks dynamically to the highest-scoring eligible workers."""
    with cluster_lock:
        db.expire_all()
        query = (
            db.query(TaskChunk)
            .join(ComputationalTask, TaskChunk.task_id == ComputationalTask.id)
            .filter(
                TaskChunk.status == "pending",
                ComputationalTask.status.in_(("queued", "running")),
            )
            .order_by(TaskChunk.estimated_cost.desc(), TaskChunk.created_at.asc(), TaskChunk.chunk_index.asc())
        )
        if task_id:
            query = query.filter(TaskChunk.task_id == task_id)

        pending_chunks = query.all()
        if not pending_chunks:
            return 0

        workers = db.query(WorkerNode).all()
        if not workers:
            return 0

        assigned_count = 0
        now = utc_now()

        for chunk in pending_chunks:
            # Find workers that previously failed/rejected this specific chunk so we prefer alternatives if available
            prior_bad = {
                a.worker_id
                for a in db.query(TaskAssignment)
                .filter(
                    TaskAssignment.chunk_id == chunk.id,
                    TaskAssignment.status.in_(("failed_worker_offline", "failed_execution", "rejected_verification")),
                )
                .all()
            }

            eligible_workers: List[WorkerNode] = []
            for w in workers:
                ok, _ = check_worker_eligibility(w, excluded_worker_ids=prior_bad)
                if ok:
                    eligible_workers.append(w)

            # If only previously failed worker is currently online and it recovered, allow fallback
            if not eligible_workers and prior_bad:
                for w in workers:
                    ok, _ = check_worker_eligibility(w, excluded_worker_ids=None)
                    if ok:
                        eligible_workers.append(w)

            if not eligible_workers:
                continue

            max_mem = max(w.available_memory_mb for w in eligible_workers)
            max_cores = max(w.cpu_cores for w in eligible_workers)

            best_worker = None
            best_score = -1.0
            best_breakdown: Dict[str, Any] = {}
            best_reason = ""

            for w in eligible_workers:
                score, breakdown, reason = score_worker_for_chunk(
                    w,
                    max_pool_mem_mb=max_mem,
                    max_pool_cores=max_cores,
                    chunk_cost=chunk.estimated_cost,
                )
                if score > best_score:
                    best_score = score
                    best_worker = w
                    best_breakdown = breakdown
                    best_reason = reason

            if best_worker is None:
                continue

            # Assign chunk
            chunk.status = "assigned"
            chunk.assigned_worker_id = best_worker.id
            best_worker.active_chunks_count += 1
            best_worker.status = "busy"
            best_worker.last_score = best_score
            best_worker.last_score_reason = best_reason

            task = db.query(ComputationalTask).filter(ComputationalTask.id == chunk.task_id).first()
            if task and task.status == "queued":
                task.status = "running"
                if task.started_at is None:
                    task.started_at = now

            assignment = TaskAssignment(
                task_id=chunk.task_id,
                chunk_id=chunk.id,
                worker_id=best_worker.id,
                scheduler_score=best_score,
                score_breakdown_json=json.dumps(best_breakdown),
                selection_reason=best_reason,
                status="active",
                assigned_at=now,
                updated_at=now,
            )
            db.add(assignment)
            assigned_count += 1

            log_activity(
                db,
                event_type="chunk_assigned",
                message=f"Assigned chunk #{chunk.chunk_index} of {chunk.task_id} to {best_worker.device_name} (score {best_score:.3f})",
                severity="info",
                actor_type="scheduler",
                actor_id="smart-scheduler",
                target_id=chunk.task_id,
                details={
                    "chunk_id": chunk.id,
                    "chunk_index": chunk.chunk_index,
                    "worker_id": best_worker.id,
                    "worker_name": best_worker.device_name,
                    "score": best_score,
                    "reason": best_reason,
                },
            )

        if assigned_count > 0:
            db.commit()
            fire_and_forget_broadcast(
                "scheduler_dispatch",
                {"assigned_chunks": assigned_count, "task_id": task_id},
                channels=("dashboard", "workers", "tasks"),
            )

        return assigned_count
