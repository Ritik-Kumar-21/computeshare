"""Analytics, live benchmarking, resource telemetry, scheduler inspection, network topology, and activity logs."""

import asyncio
from datetime import timedelta
import json
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.tasks import create_and_dispatch_task
from app.core.config import get_settings
from app.core.security import utc_now
from app.database.session import SessionLocal, get_db
from app.models.models import (
    ActivityLog,
    BenchmarkRecord,
    ComputationalTask,
    TaskAssignment,
    TaskChunk,
    TaskResult,
    User,
    WorkerHeartbeat,
    WorkerNode,
)
from app.scheduler.scheduler import (
    evaluate_cluster_scores,
    get_scheduler_weights,
    set_scheduler_weights,
)
from app.schemas.schemas import (
    BenchmarkRecordResponse,
    BenchmarkRunRequest,
    SchedulerConfigUpdate,
    TaskCreateRequest,
)
from app.services.activity import log_activity
from app.tasks.compute_engine import (
    choose_chunk_count,
    execute_single_device_task,
    normalize_and_validate_parameters,
)


router = APIRouter(prefix="/api", tags=["Analytics & Operations"])


@router.get("/analytics/overview")
def get_cluster_overview(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregate live cluster metrics, task summary, verification counts, and time series."""
    workers = db.query(WorkerNode).all()
    tasks = db.query(ComputationalTask).order_by(ComputationalTask.created_at.desc()).all()

    active_workers = [w for w in workers if w.status in ("online", "idle", "busy")]
    online_workers = len(active_workers)
    busy_workers = sum(1 for w in workers if w.status == "busy")
    idle_workers = sum(1 for w in workers if w.status in ("online", "idle"))
    offline_workers = sum(1 for w in workers if w.status == "offline")
    error_workers = sum(1 for w in workers if w.status == "error")

    total_cores = sum(w.cpu_cores for w in active_workers)
    avg_cpu_used = (
        sum(w.cpu_utilization for w in active_workers) / len(active_workers)
        if active_workers
        else 0.0
    )
    available_cpu_capacity_pct = round(max(0.0, 100.0 - avg_cpu_used), 2) if active_workers else 0.0

    total_mem_mb = round(sum(w.total_memory_mb for w in active_workers), 1)
    available_mem_mb = round(sum(w.available_memory_mb for w in active_workers), 1)

    running_tasks = sum(1 for t in tasks if t.status in ("queued", "running"))
    completed_tasks = sum(1 for t in tasks if t.status == "completed")
    failed_tasks = sum(1 for t in tasks if t.status == "failed")

    # Verification counters
    verified_results = db.query(TaskResult).filter(TaskResult.verification_status == "verified").count()
    rejected_results = db.query(TaskResult).filter(TaskResult.verification_status == "rejected").count()
    pending_chunks = db.query(TaskChunk).filter(TaskChunk.status.in_(("pending", "assigned", "running"))).count()

    # Network health assessment
    if online_workers == 0:
        health_status = "standby"
        health_score = 0
    elif error_workers > 0 or rejected_results > 5:
        health_status = "degraded"
        health_score = max(45, int(100 - (error_workers / max(1, len(workers))) * 40))
    else:
        health_status = "healthy"
        health_score = min(100, 85 + min(15, online_workers * 3))

    # Telemetry series (last 30 heartbeat samples aggregated by 5s buckets or latest points)
    cutoff = utc_now() - timedelta(minutes=15)
    recent_hbs = (
        db.query(WorkerHeartbeat)
        .filter(WorkerHeartbeat.recorded_at >= cutoff)
        .order_by(WorkerHeartbeat.recorded_at.desc())
        .limit(180)
        .all()
    )
    recent_hbs.reverse()

    bucket_map: Dict[str, Dict[str, Any]] = {}
    for hb in recent_hbs:
        key = hb.recorded_at.strftime("%H:%M:%S")
        if key not in bucket_map:
            bucket_map[key] = {"time": key, "cpu_sum": 0.0, "mem_sum": 0.0, "active_sum": 0, "count": 0}
        b = bucket_map[key]
        b["cpu_sum"] += hb.cpu_utilization
        b["mem_sum"] += hb.memory_utilization
        b["active_sum"] += hb.active_chunks_count
        b["count"] += 1

    telemetry_series = [
        {
            "time": b["time"],
            "cpu_utilization": round(b["cpu_sum"] / b["count"], 1),
            "memory_utilization": round(b["mem_sum"] / b["count"], 1),
            "active_chunks": b["active_sum"],
            "reporting_workers": b["count"],
        }
        for b in list(bucket_map.values())[-24:]
    ]

    recent_activity_rows = (
        db.query(ActivityLog)
        .order_by(ActivityLog.created_at.desc())
        .limit(15)
        .all()
    )
    recent_activity = [
        {
            "id": a.id,
            "event_type": a.event_type,
            "severity": a.severity,
            "actor_type": a.actor_type,
            "actor_id": a.actor_id,
            "target_id": a.target_id,
            "message": a.message,
            "details": json.loads(a.details_json) if a.details_json else {},
            "created_at": a.created_at.isoformat(),
        }
        for a in recent_activity_rows
    ]

    active_tasks_list = [
        {
            "id": t.id,
            "title": t.title,
            "task_type": t.task_type,
            "status": t.status,
            "total_chunks": t.total_chunks,
            "completed_chunks": t.completed_chunks,
            "failed_chunks": t.failed_chunks,
            "verified_chunks": t.verified_chunks,
            "progress_percent": t.progress_percent,
            "execution_time_ms": t.execution_time_ms,
            "created_at": t.created_at.isoformat(),
        }
        for t in tasks[:10]
    ]

    return {
        "has_live_workers": online_workers > 0,
        "cluster_metrics": {
            "total_registered_nodes": len(workers),
            "active_workers": online_workers,
            "busy_workers": busy_workers,
            "idle_workers": idle_workers,
            "offline_workers": offline_workers,
            "error_workers": error_workers,
            "running_tasks": running_tasks,
            "completed_tasks": completed_tasks,
            "failed_tasks": failed_tasks,
            "total_tasks": len(tasks),
            "total_cpu_cores": total_cores,
            "avg_cpu_utilization": round(avg_cpu_used, 2),
            "available_cpu_capacity_pct": available_cpu_capacity_pct,
            "total_memory_mb": total_mem_mb,
            "available_memory_mb": available_mem_mb,
        },
        "network_health": {
            "status": health_status,
            "score": health_score,
            "heartbeat_timeout_seconds": get_settings().HEARTBEAT_TIMEOUT_SECONDS,
        },
        "verification_stats": {
            "verified": verified_results,
            "rejected": rejected_results,
            "pending": pending_chunks,
        },
        "telemetry_series": telemetry_series,
        "recent_tasks": active_tasks_list,
        "recent_activity": recent_activity,
    }


@router.get("/analytics/resources")
def get_resource_telemetry(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Per-worker live metrics and historical resource utilization for Resource Monitor."""
    workers = db.query(WorkerNode).order_by(WorkerNode.registered_at.asc()).all()
    worker_snapshots = []
    history_by_worker: Dict[str, List[Dict[str, Any]]] = {}

    for w in workers:
        hbs = (
            db.query(WorkerHeartbeat)
            .filter(WorkerHeartbeat.worker_id == w.id)
            .order_by(WorkerHeartbeat.recorded_at.desc())
            .limit(30)
            .all()
        )
        hbs.reverse()
        worker_snapshots.append({
            "id": w.id,
            "device_name": w.device_name,
            "os_name": w.os_name,
            "status": w.status,
            "cpu_cores": w.cpu_cores,
            "cpu_utilization": w.cpu_utilization,
            "memory_utilization": w.memory_utilization,
            "available_memory_mb": w.available_memory_mb,
            "total_memory_mb": w.total_memory_mb,
            "active_chunks_count": w.active_chunks_count,
            "max_concurrent_chunks": w.max_concurrent_chunks,
            "completed_chunks_count": w.completed_chunks_count,
            "last_heartbeat_at": w.last_heartbeat_at.isoformat(),
        })
        history_by_worker[w.id] = [
            {
                "time": h.recorded_at.strftime("%H:%M:%S"),
                "cpu": round(h.cpu_utilization, 1),
                "memory": round(h.memory_utilization, 1),
                "available_memory_mb": round(h.available_memory_mb, 1),
                "active_chunks": h.active_chunks_count,
                "latency_ms": h.latency_ms,
            }
            for h in hbs
        ]

    return {
        "workers": worker_snapshots,
        "history_by_worker": history_by_worker,
    }


@router.get("/analytics/performance")
def get_performance_analytics(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return benchmark records, verification breakdown, and worker contributions."""
    benchmarks = (
        db.query(BenchmarkRecord)
        .order_by(BenchmarkRecord.created_at.desc())
        .limit(25)
        .all()
    )

    serialized_benchmarks = [
        BenchmarkRecordResponse(
            id=b.id,
            task_type=b.task_type,
            parameters=json.loads(b.parameters_json),
            single_device_time_ms=b.single_device_time_ms,
            distributed_time_ms=b.distributed_time_ms,
            worker_count=b.worker_count,
            total_chunks=b.total_chunks,
            failed_chunks=b.failed_chunks,
            avg_cpu_utilization=b.avg_cpu_utilization,
            throughput_chunks_per_sec=b.throughput_chunks_per_sec,
            throughput_ops_per_sec=b.throughput_ops_per_sec,
            speedup=b.speedup,
            parallel_efficiency=b.parallel_efficiency,
            single_result_checksum=b.single_result_checksum,
            distributed_result_checksum=b.distributed_result_checksum,
            results_match=b.results_match,
            worker_contributions=json.loads(b.worker_contributions_json),
            notes=b.notes,
            created_at=b.created_at,
        )
        for b in benchmarks
    ]

    workers = db.query(WorkerNode).all()
    worker_contributions = [
        {
            "worker_id": w.id,
            "device_name": w.device_name,
            "status": w.status,
            "cpu_cores": w.cpu_cores,
            "completed_chunks": w.completed_chunks_count,
            "failed_chunks": w.failed_chunks_count,
            "rejected_chunks": w.rejected_chunks_count,
            "reliability_score": w.reliability_score,
        }
        for w in workers
    ]

    verified_count = db.query(TaskResult).filter(TaskResult.verification_status == "verified").count()
    rejected_count = db.query(TaskResult).filter(TaskResult.verification_status == "rejected").count()
    recomputed_count = db.query(TaskResult).filter(TaskResult.recomputed_match.is_(True)).count()
    pending_count = db.query(TaskChunk).filter(TaskChunk.status.in_(("pending", "assigned", "running"))).count()

    recent_results = (
        db.query(TaskResult)
        .order_by(TaskResult.submitted_at.desc())
        .limit(20)
        .all()
    )

    return {
        "benchmarks": serialized_benchmarks,
        "worker_contributions": worker_contributions,
        "verification": {
            "verified": verified_count,
            "rejected": rejected_count,
            "pending": pending_count,
            "independently_recomputed": recomputed_count,
            "recent_results": [
                {
                    "id": r.id,
                    "task_id": r.task_id,
                    "chunk_id": r.chunk_id,
                    "worker_id": r.worker_id,
                    "verification_status": r.verification_status,
                    "verification_method": r.verification_method,
                    "recomputed_match": r.recomputed_match,
                    "verification_notes": r.verification_notes,
                    "is_duplicate": r.is_duplicate,
                    "execution_time_ms": r.execution_time_ms,
                    "submitted_at": r.submitted_at.isoformat(),
                }
                for r in recent_results
            ],
        },
    }


def _estimate_ops_count(task_type: str, params: Dict[str, Any]) -> int:
    if task_type == "summation":
        return int(params["end"] - params["start"] + 1)
    if task_type == "prime_count":
        return int(params["end"] - params["start"] + 1)
    if task_type == "matrix_multiply":
        size = int(params["size"])
        return int((size ** 3) * params.get("rounds", 1))
    if task_type == "numerical_simulation":
        return int(params["iterations"])
    return 1


@router.post("/analytics/benchmark", response_model=BenchmarkRecordResponse)
async def run_live_benchmark(
    payload: BenchmarkRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Execute a genuine Single-Device vs Distributed benchmark using real connected workers."""
    try:
        normalized_params, _ = normalize_and_validate_parameters(payload.task_type, payload.parameters)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    active_workers = (
        db.query(WorkerNode)
        .filter(WorkerNode.status.in_(("online", "idle", "busy")))
        .all()
    )
    if not active_workers:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least 1 active online worker is required to run a live distributed benchmark. Start worker agents first.",
        )

    num_chunks = choose_chunk_count(
        payload.task_type,
        normalized_params,
        active_workers=len(active_workers),
        requested=payload.num_chunks,
    )

    # 1. Measure single-device execution baseline in a thread so event loop serves workers concurrently
    single_result, single_time_ms = await asyncio.to_thread(
        execute_single_device_task,
        payload.task_type,
        normalized_params,
        num_chunks,
    )
    single_checksum = str(single_result.get("result_checksum", ""))

    # 2. Dispatch real distributed task across connected workers
    dist_req = TaskCreateRequest(
        title=f"Benchmark: {payload.task_type}",
        task_type=payload.task_type,
        parameters=normalized_params,
        num_chunks=num_chunks,
    )
    t_start = time.perf_counter()
    dist_task = create_and_dispatch_task(db, current_user, dist_req)
    task_id = dist_task.id

    # Wait up to 60s for workers to finish processing all chunks
    timeout_sec = 60.0
    final_task_state = None
    while (time.perf_counter() - t_start) < timeout_sec:
        await asyncio.sleep(0.05)
        check_db = SessionLocal()
        try:
            refreshed = check_db.query(ComputationalTask).filter(ComputationalTask.id == task_id).first()
            if refreshed and refreshed.status in ("completed", "failed", "cancelled"):
                final_task_state = refreshed.status
                break
        finally:
            check_db.close()

    distributed_time_ms = round((time.perf_counter() - t_start) * 1000.0, 3)

    if final_task_state != "completed":
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail=f"Distributed benchmark task {task_id} ended in state '{final_task_state or 'timeout'}' before completion.",
        )

    # Read finalized task & verified results
    db.expire_all()
    completed_task = db.query(ComputationalTask).filter(ComputationalTask.id == task_id).first()
    dist_final = json.loads(completed_task.final_result_json) if completed_task and completed_task.final_result_json else {}
    dist_checksum = str(dist_final.get("result_checksum", ""))
    results_match = single_checksum == dist_checksum

    verified_rows = (
        db.query(TaskResult)
        .filter(TaskResult.task_id == task_id, TaskResult.verification_status == "verified")
        .all()
    )
    worker_map = {w.id: w for w in db.query(WorkerNode).all()}
    contrib_agg: Dict[str, Dict[str, Any]] = {}
    for res in verified_rows:
        w = worker_map.get(res.worker_id)
        if res.worker_id not in contrib_agg:
            contrib_agg[res.worker_id] = {
                "worker_id": res.worker_id,
                "device_name": w.device_name if w else res.worker_id,
                "cpu_cores": w.cpu_cores if w else 1,
                "chunks_processed": 0,
                "total_compute_ms": 0.0,
            }
        contrib_agg[res.worker_id]["chunks_processed"] += 1
        contrib_agg[res.worker_id]["total_compute_ms"] += float(res.execution_time_ms)

    contributions = []
    for item in contrib_agg.values():
        cnt = max(1, item["chunks_processed"])
        item["avg_chunk_time_ms"] = round(item["total_compute_ms"] / cnt, 2)
        item["total_compute_ms"] = round(item["total_compute_ms"], 2)
        contributions.append(item)

    participating_workers = max(1, len(contributions))
    speedup = round(single_time_ms / max(0.001, distributed_time_ms), 3)
    parallel_efficiency = round(speedup / participating_workers, 3)

    dist_sec = max(0.001, distributed_time_ms / 1000.0)
    throughput_chunks = round(num_chunks / dist_sec, 2)
    ops_count = _estimate_ops_count(payload.task_type, normalized_params)
    throughput_ops = round(ops_count / dist_sec, 2)

    avg_cpu = round(
        sum(w.cpu_utilization for w in active_workers) / max(1, len(active_workers)),
        2,
    )

    notes = (
        f"Measured across {participating_workers} active worker(s) over {num_chunks} chunks. "
        + (
            "Single-worker baseline vs distributed network round-trip overhead may yield speedup <= 1.0x when only 1 worker is online."
            if participating_workers == 1
            else f"Achieved {speedup:.2f}x speedup ({parallel_efficiency * 100:.1f}% parallel efficiency)."
        )
    )

    record = BenchmarkRecord(
        created_by=current_user.id,
        task_type=payload.task_type,
        parameters_json=json.dumps(normalized_params),
        single_device_time_ms=single_time_ms,
        distributed_time_ms=distributed_time_ms,
        worker_count=participating_workers,
        total_chunks=num_chunks,
        failed_chunks=completed_task.rejected_chunks if completed_task else 0,
        avg_cpu_utilization=avg_cpu,
        throughput_chunks_per_sec=throughput_chunks,
        throughput_ops_per_sec=throughput_ops,
        speedup=speedup,
        parallel_efficiency=parallel_efficiency,
        single_result_checksum=single_checksum,
        distributed_result_checksum=dist_checksum,
        results_match=results_match,
        worker_contributions_json=json.dumps(contributions),
        notes=notes,
        created_at=utc_now(),
    )
    db.add(record)

    log_activity(
        db,
        event_type="benchmark_completed",
        message=f"Benchmark {payload.task_type}: single={single_time_ms:.1f}ms vs distributed={distributed_time_ms:.1f}ms ({speedup:.2f}x across {participating_workers} workers)",
        severity="success",
        actor_type="user",
        actor_id=current_user.id,
        target_id=task_id,
        details={"speedup": speedup, "efficiency": parallel_efficiency, "results_match": results_match},
    )
    db.commit()
    db.refresh(record)

    return BenchmarkRecordResponse(
        id=record.id,
        task_type=record.task_type,
        parameters=normalized_params,
        single_device_time_ms=record.single_device_time_ms,
        distributed_time_ms=record.distributed_time_ms,
        worker_count=record.worker_count,
        total_chunks=record.total_chunks,
        failed_chunks=record.failed_chunks,
        avg_cpu_utilization=record.avg_cpu_utilization,
        throughput_chunks_per_sec=record.throughput_chunks_per_sec,
        throughput_ops_per_sec=record.throughput_ops_per_sec,
        speedup=record.speedup,
        parallel_efficiency=record.parallel_efficiency,
        single_result_checksum=record.single_result_checksum,
        distributed_result_checksum=record.distributed_result_checksum,
        results_match=record.results_match,
        worker_contributions=contributions,
        notes=record.notes,
        created_at=record.created_at,
    )


@router.get("/scheduler/status")
def get_scheduler_status(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return weighted scheduling parameters, live worker evaluations, and scheduling history."""
    evaluations = evaluate_cluster_scores(db)
    recent_assignments = (
        db.query(TaskAssignment)
        .order_by(TaskAssignment.assigned_at.desc())
        .limit(40)
        .all()
    )
    worker_names = {w.id: w.device_name for w in db.query(WorkerNode).all()}

    return {
        "weights": get_scheduler_weights(),
        "worker_evaluations": evaluations,
        "scheduling_history": [
            {
                "id": a.id,
                "task_id": a.task_id,
                "chunk_id": a.chunk_id,
                "worker_id": a.worker_id,
                "worker_name": worker_names.get(a.worker_id, a.worker_id),
                "scheduler_score": a.scheduler_score,
                "score_breakdown": json.loads(a.score_breakdown_json),
                "selection_reason": a.selection_reason,
                "status": a.status,
                "assigned_at": a.assigned_at.isoformat(),
            }
            for a in recent_assignments
        ],
    }


@router.put("/scheduler/weights")
def update_scheduler_weights(
    payload: SchedulerConfigUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Adjust and normalize weighted scheduling coefficients."""
    try:
        updated = set_scheduler_weights(
            cpu=payload.weight_cpu,
            memory=payload.weight_memory,
            load=payload.weight_load,
            reliability=payload.weight_reliability,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    log_activity(
        db,
        event_type="scheduler_config",
        message=f"Scheduler weights updated by {current_user.email}: {updated}",
        severity="info",
        actor_type="user",
        actor_id=current_user.id,
        details=updated,
        commit=True,
    )
    return {"weights": updated}


@router.get("/activity")
def get_activity_logs(
    event_type: Optional[str] = None,
    severity: Optional[str] = None,
    limit: int = 100,
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Query system-wide activity logs for auditing and failure recovery inspection."""
    query = db.query(ActivityLog)
    if event_type:
        query = query.filter(ActivityLog.event_type == event_type)
    if severity:
        query = query.filter(ActivityLog.severity == severity)
    rows = query.order_by(ActivityLog.created_at.desc()).limit(min(300, max(1, limit))).all()
    return [
        {
            "id": a.id,
            "event_type": a.event_type,
            "severity": a.severity,
            "actor_type": a.actor_type,
            "actor_id": a.actor_id,
            "target_id": a.target_id,
            "message": a.message,
            "details": json.loads(a.details_json) if a.details_json else {},
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/network/topology")
def get_network_topology(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Build live coordinator-to-worker network graph reflecting current task distribution."""
    workers = db.query(WorkerNode).order_by(WorkerNode.registered_at.asc()).all()
    running_tasks = (
        db.query(ComputationalTask)
        .filter(ComputationalTask.status.in_(("queued", "running")))
        .all()
    )
    active_chunks = (
        db.query(TaskChunk)
        .filter(TaskChunk.status.in_(("assigned", "running")))
        .all()
    )

    chunks_by_worker: Dict[str, List[Dict[str, Any]]] = {}
    for ch in active_chunks:
        if ch.assigned_worker_id:
            chunks_by_worker.setdefault(ch.assigned_worker_id, []).append({
                "chunk_id": ch.id,
                "task_id": ch.task_id,
                "chunk_index": ch.chunk_index,
                "status": ch.status,
            })

    nodes = []
    for w in workers:
        assigned = chunks_by_worker.get(w.id, [])
        nodes.append({
            "id": w.id,
            "device_name": w.device_name,
            "os_name": w.os_name,
            "cpu_cores": w.cpu_cores,
            "cpu_utilization": w.cpu_utilization,
            "memory_utilization": w.memory_utilization,
            "available_memory_mb": w.available_memory_mb,
            "total_memory_mb": w.total_memory_mb,
            "status": w.status,
            "active_chunks_count": w.active_chunks_count,
            "completed_chunks_count": w.completed_chunks_count,
            "reliability_score": w.reliability_score,
            "last_score": w.last_score,
            "last_score_reason": w.last_score_reason,
            "assigned_chunks": assigned,
            "last_heartbeat_at": w.last_heartbeat_at.isoformat(),
        })

    return {
        "coordinator": {
            "id": "coordinator-master",
            "label": "ComputeShare Coordinator",
            "active_tasks": len(running_tasks),
            "active_chunks_in_flight": len(active_chunks),
            "total_workers": len(workers),
            "online_workers": sum(1 for w in workers if w.status in ("online", "idle", "busy")),
        },
        "workers": nodes,
    }
