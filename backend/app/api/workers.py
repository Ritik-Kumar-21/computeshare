"""Worker node registration, heartbeats, inspection, and disconnection endpoints."""

import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import (
    get_current_user,
    get_current_worker,
    get_enrollment_owner,
    get_user_or_worker_auth,
)
from app.core.config import get_settings
from app.core.locks import cluster_lock
from app.core.security import (
    create_worker_token,
    enforce_rate_limit,
    generate_device_secret,
    hash_device_secret,
    utc_now,
)
from app.database.session import get_db
from app.models.models import TaskAssignment, TaskChunk, User, WorkerHeartbeat, WorkerNode
from app.scheduler.scheduler import schedule_pending_chunks
from app.schemas.schemas import (
    WorkerDetailResponse,
    WorkerHeartbeatPoint,
    WorkerHeartbeatRequest,
    WorkerNodeResponse,
    WorkerRegisterRequest,
    WorkerRegisterResponse,
)
from app.services.activity import log_activity
from app.services.ws_manager import fire_and_forget_broadcast
from app.workers.recovery import handle_worker_disconnect


router = APIRouter(prefix="/api/workers", tags=["Workers"])


@router.post("/register", response_model=WorkerRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_worker(
    payload: WorkerRegisterRequest,
    request: Request,
    owner: User = Depends(get_enrollment_owner),
    db: Session = Depends(get_db),
):
    """Register or reconnect a compute worker node with device credentials."""
    enforce_rate_limit(request, scope="worker_register", limit=60)
    settings = get_settings()
    client_ip = request.client.host if request.client else None

    with cluster_lock:
        db.expire_all()
        now = utc_now()
        existing = db.query(WorkerNode).filter(
            WorkerNode.device_identifier == payload.device_identifier
        ).first()

        device_secret = generate_device_secret()
        secret_hash = hash_device_secret(device_secret)

        if existing:
            if existing.owner_id != owner.id and owner.role != "admin":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Device identifier is already bound to another user",
                )
            existing.device_name = payload.device_name
            existing.os_name = payload.os_name
            existing.os_version = payload.os_version
            existing.architecture = payload.architecture
            existing.cpu_cores = payload.cpu_cores
            existing.total_memory_mb = payload.total_memory_mb
            existing.available_memory_mb = payload.available_memory_mb
            existing.cpu_utilization = payload.cpu_utilization
            existing.memory_utilization = payload.memory_utilization
            existing.max_concurrent_chunks = payload.max_concurrent_chunks
            existing.agent_version = payload.agent_version
            existing.ip_address = client_ip
            existing.device_secret_hash = secret_hash
            active_db_chunks = (
                db.query(TaskChunk)
                .filter(
                    TaskChunk.assigned_worker_id == existing.id,
                    TaskChunk.status.in_(("assigned", "running")),
                )
                .count()
            )
            existing.active_chunks_count = active_db_chunks
            existing.status = "busy" if active_db_chunks > 0 else "idle"
            existing.last_heartbeat_at = now
            existing.disconnected_at = None
            worker = existing
            event_msg = f"Worker re-registered and came online: {worker.device_name} ({worker.cpu_cores} cores)"
        else:
            worker = WorkerNode(
                owner_id=owner.id,
                device_identifier=payload.device_identifier,
                device_name=payload.device_name,
                os_name=payload.os_name,
                os_version=payload.os_version,
                architecture=payload.architecture,
                cpu_cores=payload.cpu_cores,
                total_memory_mb=payload.total_memory_mb,
                available_memory_mb=payload.available_memory_mb,
                cpu_utilization=payload.cpu_utilization,
                memory_utilization=payload.memory_utilization,
                status="idle",
                ip_address=client_ip,
                agent_version=payload.agent_version,
                device_secret_hash=secret_hash,
                max_concurrent_chunks=payload.max_concurrent_chunks,
                active_chunks_count=0,
                last_heartbeat_at=now,
                registered_at=now,
            )
            db.add(worker)
            db.flush()
            event_msg = f"New worker registered: {worker.device_name} ({worker.os_name}, {worker.cpu_cores} cores)"

        # Record initial heartbeat snapshot
        db.add(
            WorkerHeartbeat(
                worker_id=worker.id,
                cpu_utilization=worker.cpu_utilization,
                available_memory_mb=worker.available_memory_mb,
                memory_utilization=worker.memory_utilization,
                active_chunks_count=worker.active_chunks_count,
                status=worker.status,
                latency_ms=1.0,
                recorded_at=now,
            )
        )

        log_activity(
            db,
            event_type="worker_registered",
            message=event_msg,
            severity="success",
            actor_type="worker",
            actor_id=worker.id,
            target_id=worker.id,
            details={
                "device_name": worker.device_name,
                "os_name": worker.os_name,
                "cpu_cores": worker.cpu_cores,
                "total_memory_mb": worker.total_memory_mb,
                "ip_address": client_ip,
            },
        )
        db.commit()
        db.refresh(worker)

        # Check if there are pending chunks waiting for compute capacity
        schedule_pending_chunks(db)

        snapshot = {
            "worker_id": worker.id,
            "device_name": worker.device_name,
            "status": worker.status,
            "cpu_utilization": worker.cpu_utilization,
            "available_memory_mb": worker.available_memory_mb,
        }
        worker_token = create_worker_token(worker.id, worker.owner_id, worker.device_identifier)

    fire_and_forget_broadcast(
        "worker_updated",
        snapshot,
        channels=("dashboard", "workers"),
    )

    return WorkerRegisterResponse(
        worker_id=worker.id,
        device_identifier=worker.device_identifier,
        device_name=worker.device_name,
        worker_token=worker_token,
        device_secret=device_secret,
        heartbeat_interval_seconds=settings.HEARTBEAT_INTERVAL_SECONDS,
        status=worker.status,
    )


@router.get("", response_model=List[WorkerNodeResponse])
def list_workers(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List all registered worker nodes in the cluster."""
    workers = db.query(WorkerNode).order_by(WorkerNode.registered_at.desc()).all()
    return [WorkerNodeResponse.model_validate(w) for w in workers]


@router.get("/{worker_id}", response_model=WorkerDetailResponse)
def get_worker_detail(
    worker_id: str,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Inspect a specific worker node, its recent telemetry, and scheduling history."""
    worker = db.query(WorkerNode).filter(WorkerNode.id == worker_id).first()
    if not worker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker node not found")

    heartbeats = (
        db.query(WorkerHeartbeat)
        .filter(WorkerHeartbeat.worker_id == worker_id)
        .order_by(WorkerHeartbeat.recorded_at.desc())
        .limit(40)
        .all()
    )
    heartbeats.reverse()

    assignments = (
        db.query(TaskAssignment)
        .filter(TaskAssignment.worker_id == worker_id)
        .order_by(TaskAssignment.assigned_at.desc())
        .limit(20)
        .all()
    )
    recent_assignments = [
        {
            "id": a.id,
            "task_id": a.task_id,
            "chunk_id": a.chunk_id,
            "scheduler_score": a.scheduler_score,
            "selection_reason": a.selection_reason,
            "score_breakdown": json.loads(a.score_breakdown_json),
            "status": a.status,
            "assigned_at": a.assigned_at.isoformat(),
        }
        for a in assignments
    ]

    return WorkerDetailResponse(
        worker=WorkerNodeResponse.model_validate(worker),
        recent_heartbeats=[WorkerHeartbeatPoint.model_validate(h) for h in heartbeats],
        recent_assignments=recent_assignments,
    )


@router.post("/{worker_id}/heartbeat")
def worker_heartbeat(
    worker_id: str,
    payload: WorkerHeartbeatRequest,
    worker: WorkerNode = Depends(get_current_worker),
    db: Session = Depends(get_db),
):
    """Record live worker resource utilization and keep heartbeat alive."""
    if worker.id != worker_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Worker ID mismatch")

    with cluster_lock:
        db.expire_all()
        worker = db.query(WorkerNode).filter(WorkerNode.id == worker_id).first()
        if not worker:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker node not found")

        now = utc_now()
        was_offline = worker.status == "offline"

        worker.cpu_utilization = round(payload.cpu_utilization, 2)
        worker.available_memory_mb = round(payload.available_memory_mb, 2)
        worker.memory_utilization = round(payload.memory_utilization, 2)
        worker.last_heartbeat_at = now
        worker.disconnected_at = None

        active_db_chunks = (
            db.query(TaskChunk)
            .filter(
                TaskChunk.assigned_worker_id == worker.id,
                TaskChunk.status.in_(("assigned", "running")),
            )
            .count()
        )
        worker.active_chunks_count = active_db_chunks

        if payload.status == "error":
            worker.status = "error"
        elif active_db_chunks > 0:
            worker.status = "busy"
        else:
            worker.status = payload.status if payload.status in ("online", "idle") else "idle"

        db.add(
            WorkerHeartbeat(
                worker_id=worker.id,
                cpu_utilization=worker.cpu_utilization,
                available_memory_mb=worker.available_memory_mb,
                memory_utilization=worker.memory_utilization,
                active_chunks_count=worker.active_chunks_count,
                status=worker.status,
                latency_ms=payload.latency_ms,
                recorded_at=now,
            )
        )

        if was_offline:
            log_activity(
                db,
                event_type="worker_online",
                message=f"Worker {worker.device_name} reconnected and is {worker.status}",
                severity="success",
                actor_type="worker",
                actor_id=worker.id,
                target_id=worker.id,
            )

        db.commit()

        # Opportunistically schedule pending chunks if this worker has capacity
        if worker.active_chunks_count < worker.max_concurrent_chunks and worker.status in ("online", "idle", "busy"):
            schedule_pending_chunks(db)

        snapshot = {
            "worker_id": worker.id,
            "device_name": worker.device_name,
            "status": worker.status,
            "cpu_utilization": worker.cpu_utilization,
            "memory_utilization": worker.memory_utilization,
            "available_memory_mb": worker.available_memory_mb,
            "active_chunks_count": worker.active_chunks_count,
            "last_heartbeat_at": now.isoformat(),
        }

    fire_and_forget_broadcast("worker_updated", snapshot, channels=("dashboard", "workers"))

    return {
        "status": "ok",
        "worker_id": snapshot["worker_id"],
        "cluster_status": snapshot["status"],
        "server_time": now.isoformat(),
    }


@router.post("/{worker_id}/disconnect")
def disconnect_worker(
    worker_id: str,
    auth: tuple = Depends(get_user_or_worker_auth),
    db: Session = Depends(get_db),
):
    """Gracefully or administratively disconnect a worker and recover unfinished chunks."""
    user, auth_worker = auth
    worker = db.query(WorkerNode).filter(WorkerNode.id == worker_id).first()
    if not worker:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Worker node not found")

    if auth_worker and auth_worker.id != worker.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot disconnect another worker")
    if user and worker.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to disconnect this worker")

    reason = "Graceful agent shutdown" if auth_worker else f"Disconnected by user {user.email}"
    recovery = handle_worker_disconnect(db, worker, reason=reason)
    return {"status": "offline", **recovery}
