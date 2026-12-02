"""Unit tests for compute engine, worker handlers, scheduler, verification, and failure recovery."""

from datetime import timedelta
import json
import math

import pytest

from app.core.security import utc_now
from app.models.models import ActivityLog, ComputationalTask, TaskAssignment, TaskChunk, User, WorkerNode
from app.scheduler.scheduler import evaluate_cluster_scores, schedule_pending_chunks
from app.tasks.compute_engine import (
    aggregate_task_results,
    build_task_chunks,
    execute_chunk_locally,
    execute_single_device_task,
    normalize_and_validate_parameters,
)
from app.tasks.verifier import process_chunk_submission
from app.workers.recovery import handle_worker_disconnect, scan_and_recover_stale_workers
from task_handlers import execute_authorized_chunk


def test_compute_engine_matches_worker_handlers_all_workloads():
    cases = [
        ("summation", {"start": 1, "end": 50_000, "power": 2}),
        ("prime_count", {"start": 1, "end": 25_000}),
        ("matrix_multiply", {"size": 32, "seed_a": 7, "seed_b": 11, "rounds": 2}),
        (
            "matrix_multiply",
            {"matrix_a": [[1, 2], [3, 4]], "matrix_b": [[5, 6], [7, 8]]},
        ),
        ("numerical_simulation", {"simulation_type": "monte_carlo_pi", "iterations": 40_000, "seed": 99}),
        ("numerical_simulation", {"simulation_type": "integral_approximation", "iterations": 50_000, "a": 0.0, "b": 6.28}),
    ]

    for task_type, raw_params in cases:
        single_res, elapsed = execute_single_device_task(task_type, raw_params, num_chunks=4)
        assert elapsed >= 0.0

        norm, _ = normalize_and_validate_parameters(task_type, raw_params)
        chunks = build_task_chunks(task_type, norm, 4)
        worker_outputs = [execute_authorized_chunk(task_type, ch) for ch in chunks]
        dist_res = aggregate_task_results(task_type, norm, worker_outputs)

        assert single_res["result_checksum"] == dist_res["result_checksum"], f"Mismatch for {task_type}"

    # Verify known mathematical values
    prime_res, _ = execute_single_device_task("prime_count", {"start": 1, "end": 100}, num_chunks=4)
    assert prime_res["prime_count"] == 25

    sum_res, _ = execute_single_device_task("summation", {"start": 1, "end": 100, "power": 1}, num_chunks=4)
    assert sum_res["exact_sum_str"] == "5050"

    explicit_mat, _ = execute_single_device_task(
        "matrix_multiply",
        {"matrix_a": [[1, 2], [3, 4]], "matrix_b": [[5, 6], [7, 8]]},
        num_chunks=2,
    )
    assert explicit_mat["result_matrix"] == [[19.0, 22.0], [43.0, 50.0]]


def test_parameter_validation_rejects_unbounded_or_arbitrary_inputs():
    with pytest.raises(ValueError):
        normalize_and_validate_parameters("prime_count", {"start": 1, "end": 999_999_999})
    with pytest.raises(ValueError):
        normalize_and_validate_parameters("matrix_multiply", {"size": 2048})
    with pytest.raises(ValueError):
        normalize_and_validate_parameters("summation", {"start": 10, "end": 5})
    with pytest.raises(ValueError):
        execute_authorized_chunk("exec_shell", {"cmd": "ls"})


def test_weighted_scheduler_and_failure_recovery(isolated_app):
    _client, SessionLocal = isolated_app
    db = SessionLocal()
    try:
        user = User(
            full_name="Test Owner",
            email="sched@test.local",
            hashed_password="x",
        )
        db.add(user)
        db.flush()

        # Worker A: high capability, low CPU
        w_fast = WorkerNode(
            owner_id=user.id,
            device_identifier="dev-fast",
            device_name="Fast-Node",
            os_name="Darwin",
            cpu_cores=16,
            total_memory_mb=32768,
            available_memory_mb=24000,
            cpu_utilization=10.0,
            memory_utilization=25.0,
            status="idle",
            device_secret_hash="h1",
            max_concurrent_chunks=4,
            last_heartbeat_at=utc_now(),
        )
        # Worker B: lower capability, busy CPU
        w_slow = WorkerNode(
            owner_id=user.id,
            device_identifier="dev-slow",
            device_name="Slow-Node",
            os_name="Linux",
            cpu_cores=2,
            total_memory_mb=4096,
            available_memory_mb=1024,
            cpu_utilization=82.0,
            memory_utilization=75.0,
            status="idle",
            device_secret_hash="h2",
            max_concurrent_chunks=2,
            last_heartbeat_at=utc_now(),
        )
        db.add_all([w_fast, w_slow])
        db.flush()

        scores = evaluate_cluster_scores(db)
        assert scores[0]["device_name"] == "Fast-Node"
        assert scores[0]["score"] > scores[1]["score"]

        # Create 2-chunk task -> first chunk should go to Fast-Node
        norm, comp = normalize_and_validate_parameters("prime_count", {"start": 1, "end": 5000})
        chunks = build_task_chunks("prime_count", norm, 2)
        task = ComputationalTask(
            created_by=user.id,
            title="Unit Test Task",
            task_type="prime_count",
            parameters_json=json.dumps(norm),
            status="queued",
            total_chunks=2,
            estimated_complexity=comp,
        )
        db.add(task)
        db.flush()

        for ch in chunks:
            db.add(TaskChunk(task_id=task.id, chunk_index=ch["chunk_index"], payload_json=json.dumps(ch), status="pending"))
        db.commit()

        assigned = schedule_pending_chunks(db, task.id)
        assert assigned == 2

        db.refresh(w_fast)
        db.refresh(w_slow)
        first_assign = db.query(TaskAssignment).order_by(TaskAssignment.assigned_at.asc()).first()
        assert first_assign.worker_id == w_fast.id
        assert "Fast-Node" in first_assign.selection_reason

        # Simulate Fast-Node crashing (stale heartbeat beyond timeout)
        w_fast.last_heartbeat_at = utc_now() - timedelta(seconds=30)
        db.commit()

        events = scan_and_recover_stale_workers(db)
        assert len(events) == 1
        assert events[0]["worker_id"] == w_fast.id
        assert events[0]["recovered_chunks"] >= 1

        db.refresh(w_fast)
        assert w_fast.status == "offline"

        # Recovered chunks should now be reassigned to Slow-Node
        reassigned_chunks = (
            db.query(TaskChunk)
            .filter(TaskChunk.task_id == task.id, TaskChunk.assigned_worker_id == w_slow.id)
            .count()
        )
        assert reassigned_chunks == 2

        recovery_logs = db.query(ActivityLog).filter(ActivityLog.event_type == "failure_recovery").count()
        assert recovery_logs >= 1
    finally:
        db.close()


def test_result_verification_rejects_tampered_and_duplicate_submissions(isolated_app):
    _client, SessionLocal = isolated_app
    db = SessionLocal()
    try:
        user = User(full_name="Verifier Owner", email="ver@test.local", hashed_password="x")
        db.add(user)
        db.flush()

        w1 = WorkerNode(
            owner_id=user.id,
            device_identifier="dev-w1",
            device_name="W1",
            os_name="Linux",
            cpu_cores=4,
            total_memory_mb=8192,
            available_memory_mb=6000,
            cpu_utilization=15.0,
            memory_utilization=25.0,
            status="idle",
            device_secret_hash="h1",
            max_concurrent_chunks=2,
            last_heartbeat_at=utc_now(),
        )
        w2 = WorkerNode(
            owner_id=user.id,
            device_identifier="dev-w2",
            device_name="W2",
            os_name="Linux",
            cpu_cores=4,
            total_memory_mb=8192,
            available_memory_mb=6000,
            cpu_utilization=20.0,
            memory_utilization=25.0,
            status="idle",
            device_secret_hash="h2",
            max_concurrent_chunks=2,
            last_heartbeat_at=utc_now(),
        )
        db.add_all([w1, w2])
        db.flush()

        norm, comp = normalize_and_validate_parameters("prime_count", {"start": 1, "end": 200})
        chunks = build_task_chunks("prime_count", norm, 1)
        task = ComputationalTask(
            created_by=user.id,
            title="Verify Task",
            task_type="prime_count",
            parameters_json=json.dumps(norm),
            status="queued",
            total_chunks=1,
            estimated_complexity=comp,
        )
        db.add(task)
        db.flush()

        chunk = TaskChunk(task_id=task.id, chunk_index=0, payload_json=json.dumps(chunks[0]), status="pending")
        db.add(chunk)
        db.commit()

        schedule_pending_chunks(db, task.id)
        db.refresh(chunk)
        assigned_worker = db.query(WorkerNode).filter(WorkerNode.id == chunk.assigned_worker_id).first()

        # Submit forged prime count (wrong answer!)
        tampered = {
            "chunk_index": 0,
            "start": 1,
            "end": 200,
            "prime_count": 99,  # true count is 46
            "prime_sum_mod": 123,
            "largest_prime": 199,
            "numbers_checked": 200,
        }
        bad_outcome = process_chunk_submission(
            db, assigned_worker, chunk.id, task.id, tampered, execution_time_ms=5.0
        )
        assert bad_outcome["accepted"] is False
        assert bad_outcome["verification_status"] == "rejected"

        # Chunk should have been re-queued and assigned to the OTHER worker w2
        db.refresh(chunk)
        assert chunk.assigned_worker_id is not None
        assert chunk.assigned_worker_id != assigned_worker.id

        second_worker = db.query(WorkerNode).filter(WorkerNode.id == chunk.assigned_worker_id).first()
        valid_res = execute_chunk_locally("prime_count", chunks[0])
        ok_outcome = process_chunk_submission(
            db, second_worker, chunk.id, task.id, valid_res, execution_time_ms=8.0
        )
        assert ok_outcome["accepted"] is True
        assert ok_outcome["verification_status"] == "verified"

        # Duplicate submission must be rejected
        dup_outcome = process_chunk_submission(
            db, second_worker, chunk.id, task.id, valid_res, execution_time_ms=8.0
        )
        assert dup_outcome["accepted"] is False
        assert dup_outcome.get("is_duplicate") is True
    finally:
        db.close()
