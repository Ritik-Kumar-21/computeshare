"""Fault-tolerance and worker failure recovery engine."""

from datetime import timedelta
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.locks import cluster_lock
from app.core.security import utc_now
from app.models.models import ComputationalTask, TaskAssignment, TaskChunk, WorkerNode
from app.scheduler.scheduler import schedule_pending_chunks
from app.services.activity import log_activity
from app.services.ws_manager import fire_and_forget_broadcast


def handle_worker_disconnect(
    db: Session,
    worker: WorkerNode,
    reason: str = "Explicit worker disconnect",
) -> Dict[str, Any]:
    """Mark a worker offline and recover all of its unfinished task chunks."""
    with cluster_lock:
        db.expire_all()
        worker = db.query(WorkerNode).filter(WorkerNode.id == worker.id).first()
        if not worker:
            return {"worker_id": None, "recovered_chunks": 0, "failed_chunks": 0, "reassigned_chunks": 0}
        return _handle_worker_disconnect_locked(db, worker, reason)


def _handle_worker_disconnect_locked(
    db: Session,
    worker: WorkerNode,
    reason: str,
) -> Dict[str, Any]:
    now = utc_now()
    worker.status = "offline"
    worker.active_chunks_count = 0
    worker.disconnected_at = now

    unfinished_chunks = (
        db.query(TaskChunk)
        .filter(
            TaskChunk.assigned_worker_id == worker.id,
            TaskChunk.status.in_(("assigned", "running")),
        )
        .all()
    )

    recovered_chunk_ids: List[str] = []
    failed_chunk_ids: List[str] = []
    affected_task_ids: set[str] = set()

    for chunk in unfinished_chunks:
        affected_task_ids.add(chunk.task_id)
        active_assigns = (
            db.query(TaskAssignment)
            .filter(
                TaskAssignment.chunk_id == chunk.id,
                TaskAssignment.worker_id == worker.id,
                TaskAssignment.status == "active",
            )
            .all()
        )
        for assign in active_assigns:
            assign.status = "failed_worker_offline"
            assign.updated_at = now

        chunk.assigned_worker_id = None
        chunk.retry_count += 1
        worker.failed_chunks_count += 1

        if chunk.retry_count <= chunk.max_retries:
            chunk.status = "pending"
            chunk.started_at = None
            recovered_chunk_ids.append(chunk.id)
        else:
            chunk.status = "failed"
            failed_chunk_ids.append(chunk.id)
            task = db.query(ComputationalTask).filter(ComputationalTask.id == chunk.task_id).first()
            if task:
                task.failed_chunks += 1
                task.status = "failed"
                task.error_message = f"Chunk #{chunk.chunk_index} exceeded max retries after worker failure"

    log_activity(
        db,
        event_type="worker_offline",
        message=f"Worker {worker.device_name} ({worker.id}) went offline: {reason}",
        severity="warning",
        actor_type="recovery",
        actor_id="failure-recovery",
        target_id=worker.id,
        details={
            "reason": reason,
            "unfinished_chunks": len(unfinished_chunks),
            "recovered_chunks": len(recovered_chunk_ids),
        },
    )

    if recovered_chunk_ids:
        log_activity(
            db,
            event_type="failure_recovery",
            message=f"Recovered {len(recovered_chunk_ids)} unfinished chunk(s) from offline worker {worker.device_name} and returned to scheduler",
            severity="warning",
            actor_type="recovery",
            actor_id="failure-recovery",
            target_id=worker.id,
            details={
                "recovered_chunk_ids": recovered_chunk_ids,
                "affected_task_ids": list(affected_task_ids),
            },
        )

    db.commit()

    reassigned = 0
    if recovered_chunk_ids:
        reassigned = schedule_pending_chunks(db)

    fire_and_forget_broadcast(
        "worker_updated",
        {
            "worker_id": worker.id,
            "device_name": worker.device_name,
            "status": "offline",
            "recovered_chunks": len(recovered_chunk_ids),
            "reassigned_chunks": reassigned,
        },
        channels=("dashboard", "workers", "tasks"),
    )

    return {
        "worker_id": worker.id,
        "recovered_chunks": len(recovered_chunk_ids),
        "failed_chunks": len(failed_chunk_ids),
        "reassigned_chunks": reassigned,
    }


def scan_and_recover_stale_workers(db: Session) -> List[Dict[str, Any]]:
    """Detect workers that missed heartbeats beyond timeout and trigger failure recovery."""
    with cluster_lock:
        db.expire_all()
        settings = get_settings()
        cutoff = utc_now() - timedelta(seconds=settings.HEARTBEAT_TIMEOUT_SECONDS)

        stale_workers = (
            db.query(WorkerNode)
            .filter(
                WorkerNode.status != "offline",
                WorkerNode.last_heartbeat_at < cutoff,
            )
            .all()
        )

        events: List[Dict[str, Any]] = []
        for worker in stale_workers:
            summary = handle_worker_disconnect(
                db,
                worker,
                reason=f"Heartbeat missed for > {settings.HEARTBEAT_TIMEOUT_SECONDS}s",
            )
            events.append(summary)

        # Also periodically check if any pending chunks exist that can now be scheduled
        if not stale_workers:
            schedule_pending_chunks(db)

        return events
