"""Distributed task submission, tracking, inspection, and cancellation endpoints."""

import json
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import enforce_rate_limit, utc_now
from app.database.session import get_db
from app.models.models import (
    ComputationalTask,
    TaskAssignment,
    TaskChunk,
    TaskResult,
    User,
    WorkerNode,
)
from app.scheduler.scheduler import schedule_pending_chunks
from app.schemas.schemas import (
    ComputationalTaskDetailResponse,
    ComputationalTaskResponse,
    TaskAssignmentResponse,
    TaskChunkResponse,
    TaskCreateRequest,
    TaskResultRecordResponse,
)
from app.services.activity import log_activity
from app.services.ws_manager import fire_and_forget_broadcast
from app.tasks.compute_engine import (
    build_task_chunks,
    choose_chunk_count,
    normalize_and_validate_parameters,
)


router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


def _serialize_task(db: Session, task: ComputationalTask) -> ComputationalTaskResponse:
    worker_ids = sorted(
        {
            c.assigned_worker_id
            for c in db.query(TaskChunk.assigned_worker_id)
            .filter(TaskChunk.task_id == task.id, TaskChunk.assigned_worker_id.isnot(None))
            .all()
            if c[0]
        }
    )
    return ComputationalTaskResponse(
        id=task.id,
        created_by=task.created_by,
        title=task.title,
        task_type=task.task_type,
        parameters=json.loads(task.parameters_json),
        status=task.status,
        total_chunks=task.total_chunks,
        completed_chunks=task.completed_chunks,
        failed_chunks=task.failed_chunks,
        verified_chunks=task.verified_chunks,
        rejected_chunks=task.rejected_chunks,
        progress_percent=task.progress_percent,
        assigned_workers=worker_ids,
        final_result=json.loads(task.final_result_json) if task.final_result_json else None,
        verification_summary=json.loads(task.verification_summary_json) if task.verification_summary_json else None,
        estimated_complexity=task.estimated_complexity,
        execution_time_ms=task.execution_time_ms,
        error_message=task.error_message,
        created_at=task.created_at,
        started_at=task.started_at,
        completed_at=task.completed_at,
    )


def create_and_dispatch_task(
    db: Session,
    owner: User,
    payload: TaskCreateRequest,
) -> ComputationalTask:
    """Validate, chunk, persist, and dispatch a distributed computational task."""
    try:
        normalized_params, complexity = normalize_and_validate_parameters(payload.task_type, payload.parameters)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    active_workers_count = (
        db.query(WorkerNode)
        .filter(WorkerNode.status.in_(("online", "idle", "busy")))
        .count()
    )
    num_chunks = choose_chunk_count(
        payload.task_type,
        normalized_params,
        active_workers=active_workers_count,
        requested=payload.num_chunks,
    )
    chunk_payloads = build_task_chunks(payload.task_type, normalized_params, num_chunks)

    default_titles = {
        "summation": f"Summation ({normalized_params.get('start')}..{normalized_params.get('end')}, p={normalized_params.get('power')})",
        "prime_count": f"Prime Sieve ({normalized_params.get('start')}..{normalized_params.get('end')})",
        "matrix_multiply": f"Matrix Compute ({normalized_params.get('size')}x{normalized_params.get('size')})",
        "numerical_simulation": f"Simulation ({normalized_params.get('simulation_type')}, n={normalized_params.get('iterations')})",
    }
    title = (payload.title or "").strip() or default_titles[payload.task_type]

    now = utc_now()
    task = ComputationalTask(
        created_by=owner.id,
        title=title,
        task_type=payload.task_type,
        parameters_json=json.dumps(normalized_params),
        status="queued",
        total_chunks=len(chunk_payloads),
        completed_chunks=0,
        failed_chunks=0,
        verified_chunks=0,
        rejected_chunks=0,
        progress_percent=0.0,
        estimated_complexity=complexity,
        created_at=now,
    )
    db.add(task)
    db.flush()

    for ch in chunk_payloads:
        db.add(
            TaskChunk(
                task_id=task.id,
                chunk_index=int(ch["chunk_index"]),
                payload_json=json.dumps(ch),
                status="pending",
                estimated_cost=float(ch.get("estimated_cost", 1.0)),
                created_at=now,
            )
        )

    log_activity(
        db,
        event_type="task_created",
        message=f"Created distributed task '{task.title}' ({task.id}) split into {len(chunk_payloads)} chunks",
        severity="info",
        actor_type="user",
        actor_id=owner.id,
        target_id=task.id,
        details={
            "task_type": task.task_type,
            "total_chunks": len(chunk_payloads),
            "complexity": complexity,
        },
    )
    db.commit()
    db.refresh(task)

    # Trigger weighted scheduler immediately
    schedule_pending_chunks(db, task.id)
    db.refresh(task)

    fire_and_forget_broadcast(
        "task_updated",
        {
            "task_id": task.id,
            "title": task.title,
            "status": task.status,
            "total_chunks": task.total_chunks,
            "progress_percent": task.progress_percent,
        },
        channels=("dashboard", "tasks"),
    )
    return task


@router.post("", response_model=ComputationalTaskResponse, status_code=status.HTTP_201_CREATED)
def submit_task(
    payload: TaskCreateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Submit a new bounded distributed computational task."""
    enforce_rate_limit(request, scope="task_create", limit=60)
    task = create_and_dispatch_task(db, current_user, payload)
    return _serialize_task(db, task)


@router.get("", response_model=List[ComputationalTaskResponse])
def list_tasks(
    status_filter: Optional[str] = None,
    limit: int = 50,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List submitted computational tasks."""
    query = db.query(ComputationalTask)
    if status_filter:
        query = query.filter(ComputationalTask.status == status_filter)
    tasks = query.order_by(ComputationalTask.created_at.desc()).limit(min(200, max(1, limit))).all()
    return [_serialize_task(db, t) for t in tasks]


@router.get("/{task_id}", response_model=ComputationalTaskDetailResponse)
def get_task_detail(
    task_id: str,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fetch complete details for a distributed task including chunks, assignments, and results."""
    task = db.query(ComputationalTask).filter(ComputationalTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    chunks = (
        db.query(TaskChunk)
        .filter(TaskChunk.task_id == task_id)
        .order_by(TaskChunk.chunk_index.asc())
        .all()
    )
    assignments = (
        db.query(TaskAssignment)
        .filter(TaskAssignment.task_id == task_id)
        .order_by(TaskAssignment.assigned_at.desc())
        .all()
    )
    results = (
        db.query(TaskResult)
        .filter(TaskResult.task_id == task_id)
        .order_by(TaskResult.submitted_at.desc())
        .all()
    )

    return ComputationalTaskDetailResponse(
        task=_serialize_task(db, task),
        chunks=[
            TaskChunkResponse(
                id=c.id,
                task_id=c.task_id,
                chunk_index=c.chunk_index,
                payload=json.loads(c.payload_json),
                status=c.status,
                assigned_worker_id=c.assigned_worker_id,
                retry_count=c.retry_count,
                max_retries=c.max_retries,
                estimated_cost=c.estimated_cost,
                execution_time_ms=c.execution_time_ms,
                created_at=c.created_at,
                started_at=c.started_at,
                completed_at=c.completed_at,
            )
            for c in chunks
        ],
        assignments=[
            TaskAssignmentResponse(
                id=a.id,
                task_id=a.task_id,
                chunk_id=a.chunk_id,
                worker_id=a.worker_id,
                scheduler_score=a.scheduler_score,
                score_breakdown=json.loads(a.score_breakdown_json),
                selection_reason=a.selection_reason,
                status=a.status,
                assigned_at=a.assigned_at,
            )
            for a in assignments
        ],
        results=[
            TaskResultRecordResponse(
                id=r.id,
                task_id=r.task_id,
                chunk_id=r.chunk_id,
                worker_id=r.worker_id,
                result=json.loads(r.result_json),
                result_checksum=r.result_checksum,
                execution_time_ms=r.execution_time_ms,
                verification_status=r.verification_status,
                verification_method=r.verification_method,
                recomputed_match=r.recomputed_match,
                verification_notes=r.verification_notes,
                is_duplicate=r.is_duplicate,
                submitted_at=r.submitted_at,
                verified_at=r.verified_at,
            )
            for r in results
        ],
    )


@router.post("/{task_id}/cancel", response_model=ComputationalTaskResponse)
def cancel_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Cancel an active or queued distributed task and release assigned worker slots."""
    task = db.query(ComputationalTask).filter(ComputationalTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    if task.status in ("completed", "cancelled"):
        return _serialize_task(db, task)

    now = utc_now()
    task.status = "cancelled"
    task.completed_at = now

    chunks = (
        db.query(TaskChunk)
        .filter(
            TaskChunk.task_id == task_id,
            TaskChunk.status.in_(("pending", "assigned", "running")),
        )
        .all()
    )
    for ch in chunks:
        if ch.assigned_worker_id and ch.status in ("assigned", "running"):
            worker = db.query(WorkerNode).filter(WorkerNode.id == ch.assigned_worker_id).first()
            if worker:
                worker.active_chunks_count = max(0, worker.active_chunks_count - 1)
                if worker.active_chunks_count == 0 and worker.status == "busy":
                    worker.status = "idle"
        ch.status = "cancelled"

    active_assigns = (
        db.query(TaskAssignment)
        .filter(TaskAssignment.task_id == task_id, TaskAssignment.status == "active")
        .all()
    )
    for assign in active_assigns:
        assign.status = "cancelled"

    log_activity(
        db,
        event_type="task_cancelled",
        message=f"Task '{task.title}' ({task.id}) cancelled by {current_user.email}",
        severity="warning",
        actor_type="user",
        actor_id=current_user.id,
        target_id=task.id,
    )
    db.commit()
    db.refresh(task)

    fire_and_forget_broadcast(
        "task_updated",
        {"task_id": task.id, "status": "cancelled"},
        channels=("dashboard", "tasks"),
    )
    return _serialize_task(db, task)
