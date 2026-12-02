"""Worker execution endpoints for polling assigned chunks and submitting results."""

import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_worker
from app.core.locks import cluster_lock
from app.core.security import utc_now
from app.database.session import get_db
from app.models.models import ComputationalTask, TaskChunk, WorkerNode
from app.scheduler.scheduler import schedule_pending_chunks
from app.schemas.schemas import WorkerChunkPollResponse, WorkerChunkResultSubmit
from app.tasks.verifier import process_chunk_submission


router = APIRouter(prefix="/api/worker/tasks", tags=["Worker Execution"])


@router.get("", response_model=WorkerChunkPollResponse)
def poll_worker_tasks(
    worker: WorkerNode = Depends(get_current_worker),
    db: Session = Depends(get_db),
):
    """Fetch task chunks assigned to the authenticated worker node."""
    with cluster_lock:
        db.expire_all()
        worker = db.query(WorkerNode).filter(WorkerNode.id == worker.id).first()
        now = utc_now()
        worker.last_heartbeat_at = now
        if worker.status == "offline":
            worker.status = "idle"
        db.commit()

        # Run scheduler if worker has spare capacity
        if worker.active_chunks_count < worker.max_concurrent_chunks:
            schedule_pending_chunks(db)

        assigned_chunks = (
            db.query(TaskChunk)
            .join(ComputationalTask, TaskChunk.task_id == ComputationalTask.id)
            .filter(
                TaskChunk.assigned_worker_id == worker.id,
                TaskChunk.status == "assigned",
                ComputationalTask.status.in_(("queued", "running")),
            )
            .order_by(TaskChunk.created_at.asc(), TaskChunk.chunk_index.asc())
            .all()
        )

        dispatched = []
        for chunk in assigned_chunks:
            chunk.status = "running"
            chunk.started_at = now
            task = db.query(ComputationalTask).filter(ComputationalTask.id == chunk.task_id).first()
            if task:
                task.status = "running"
                if task.started_at is None:
                    task.started_at = now
            dispatched.append(
                {
                    "chunk_id": chunk.id,
                    "task_id": chunk.task_id,
                    "task_type": task.task_type if task else "unknown",
                    "chunk_index": chunk.chunk_index,
                    "payload": json.loads(chunk.payload_json),
                }
            )

        if dispatched:
            worker.status = "busy"
        db.commit()

        return WorkerChunkPollResponse(chunks=dispatched, server_time=now)


@router.post("/{chunk_id}/result")
def submit_chunk_result(
    chunk_id: str,
    payload: WorkerChunkResultSubmit,
    worker: WorkerNode = Depends(get_current_worker),
    db: Session = Depends(get_db),
):
    """Submit computed chunk output back to the coordinator for verification and aggregation."""
    worker.last_heartbeat_at = utc_now()
    try:
        outcome = process_chunk_submission(
            db=db,
            worker=worker,
            chunk_id=chunk_id,
            task_id=payload.task_id,
            submitted_result=payload.result,
            execution_time_ms=payload.execution_time_ms,
            reported_status=payload.status,
            error_message=payload.error_message,
        )
        return outcome
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
