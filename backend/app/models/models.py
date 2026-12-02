"""SQLAlchemy ORM models for ComputeShare."""

from datetime import datetime
import uuid

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.security import utc_now
from app.database.session import Base


def _short_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


class User(Base):
    """Registered ComputeShare user account."""

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    full_name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(32), default="user", nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    last_login_at = Column(DateTime, nullable=True)

    workers = relationship("WorkerNode", back_populates="owner", cascade="all, delete-orphan")
    tasks = relationship("ComputationalTask", back_populates="creator", cascade="all, delete-orphan")


class WorkerNode(Base):
    """Registered compute worker node running the ComputeShare agent."""

    __tablename__ = "worker_nodes"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("wrk"))
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_identifier = Column(String(128), unique=True, index=True, nullable=False)
    device_name = Column(String(120), nullable=False)
    os_name = Column(String(64), nullable=False)
    os_version = Column(String(128), nullable=True)
    architecture = Column(String(64), nullable=True)
    cpu_cores = Column(Integer, nullable=False, default=1)
    total_memory_mb = Column(Float, nullable=False, default=1024.0)
    available_memory_mb = Column(Float, nullable=False, default=512.0)
    cpu_utilization = Column(Float, nullable=False, default=0.0)
    memory_utilization = Column(Float, nullable=False, default=0.0)
    status = Column(String(24), nullable=False, default="online", index=True)  # online, busy, idle, offline, error
    ip_address = Column(String(64), nullable=True)
    agent_version = Column(String(32), nullable=True, default="2.0.0")
    device_secret_hash = Column(String(128), nullable=False)

    max_concurrent_chunks = Column(Integer, nullable=False, default=2)
    active_chunks_count = Column(Integer, nullable=False, default=0)
    completed_chunks_count = Column(Integer, nullable=False, default=0)
    failed_chunks_count = Column(Integer, nullable=False, default=0)
    rejected_chunks_count = Column(Integer, nullable=False, default=0)

    reliability_score = Column(Float, nullable=False, default=1.0)
    last_score = Column(Float, nullable=False, default=0.0)
    last_score_reason = Column(Text, nullable=True)

    last_heartbeat_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    registered_at = Column(DateTime, default=utc_now, nullable=False)
    disconnected_at = Column(DateTime, nullable=True)

    owner = relationship("User", back_populates="workers")
    heartbeats = relationship("WorkerHeartbeat", back_populates="worker", cascade="all, delete-orphan")
    assignments = relationship("TaskAssignment", back_populates="worker", cascade="all, delete-orphan")
    results = relationship("TaskResult", back_populates="worker", cascade="all, delete-orphan")


class ComputationalTask(Base):
    """Distributed computational workload submitted by an authorized user."""

    __tablename__ = "computational_tasks"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("tsk"))
    created_by = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    task_type = Column(String(48), nullable=False, index=True)  # summation, prime_count, matrix_multiply, numerical_simulation
    parameters_json = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="queued", index=True)  # queued, running, completed, failed, cancelled

    total_chunks = Column(Integer, nullable=False, default=1)
    completed_chunks = Column(Integer, nullable=False, default=0)
    failed_chunks = Column(Integer, nullable=False, default=0)
    verified_chunks = Column(Integer, nullable=False, default=0)
    rejected_chunks = Column(Integer, nullable=False, default=0)
    progress_percent = Column(Float, nullable=False, default=0.0)

    final_result_json = Column(Text, nullable=True)
    verification_summary_json = Column(Text, nullable=True)
    estimated_complexity = Column(Float, nullable=False, default=1.0)
    execution_time_ms = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)

    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    creator = relationship("User", back_populates="tasks")
    chunks = relationship("TaskChunk", back_populates="task", cascade="all, delete-orphan", order_by="TaskChunk.chunk_index")
    assignments = relationship("TaskAssignment", back_populates="task", cascade="all, delete-orphan")
    results = relationship("TaskResult", back_populates="task", cascade="all, delete-orphan")


class TaskChunk(Base):
    """Independent computational unit of a ComputationalTask."""

    __tablename__ = "task_chunks"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("chk"))
    task_id = Column(String(32), ForeignKey("computational_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False)
    payload_json = Column(Text, nullable=False)
    status = Column(String(24), nullable=False, default="pending", index=True)  # pending, assigned, running, completed, failed, cancelled
    assigned_worker_id = Column(String(32), ForeignKey("worker_nodes.id", ondelete="SET NULL"), nullable=True, index=True)

    retry_count = Column(Integer, nullable=False, default=0)
    max_retries = Column(Integer, nullable=False, default=3)
    estimated_cost = Column(Float, nullable=False, default=1.0)
    execution_time_ms = Column(Float, nullable=True)

    created_at = Column(DateTime, default=utc_now, nullable=False)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    task = relationship("ComputationalTask", back_populates="chunks")
    assignments = relationship("TaskAssignment", back_populates="chunk", cascade="all, delete-orphan")
    results = relationship("TaskResult", back_populates="chunk", cascade="all, delete-orphan")


class TaskAssignment(Base):
    """Scheduling record linking a TaskChunk to a WorkerNode with scoring rationale."""

    __tablename__ = "task_assignments"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("asg"))
    task_id = Column(String(32), ForeignKey("computational_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id = Column(String(32), ForeignKey("task_chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(String(32), ForeignKey("worker_nodes.id", ondelete="CASCADE"), nullable=False, index=True)

    scheduler_score = Column(Float, nullable=False, default=0.0)
    score_breakdown_json = Column(Text, nullable=False)
    selection_reason = Column(Text, nullable=False)
    status = Column(String(32), nullable=False, default="active")  # active, completed, failed_worker_offline, failed_execution, rejected_verification, reassigned, cancelled

    assigned_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    task = relationship("ComputationalTask", back_populates="assignments")
    chunk = relationship("TaskChunk", back_populates="assignments")
    worker = relationship("WorkerNode", back_populates="assignments")


class TaskResult(Base):
    """Result submitted by a worker for a chunk along with verification metadata."""

    __tablename__ = "task_results"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("res"))
    task_id = Column(String(32), ForeignKey("computational_tasks.id", ondelete="CASCADE"), nullable=False, index=True)
    chunk_id = Column(String(32), ForeignKey("task_chunks.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(String(32), ForeignKey("worker_nodes.id", ondelete="CASCADE"), nullable=False, index=True)

    result_json = Column(Text, nullable=False)
    result_checksum = Column(String(64), nullable=False)
    execution_time_ms = Column(Float, nullable=False, default=0.0)

    verification_status = Column(String(24), nullable=False, default="pending", index=True)  # pending, verified, rejected
    verification_method = Column(String(48), nullable=False, default="schema_and_bounds")
    recomputed_match = Column(Boolean, nullable=True)
    verification_notes = Column(Text, nullable=True)
    is_duplicate = Column(Boolean, nullable=False, default=False)

    submitted_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    verified_at = Column(DateTime, nullable=True)

    task = relationship("ComputationalTask", back_populates="results")
    chunk = relationship("TaskChunk", back_populates="results")
    worker = relationship("WorkerNode", back_populates="results")


class WorkerHeartbeat(Base):
    """Time-series telemetry snapshot reported by a WorkerNode."""

    __tablename__ = "worker_heartbeats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    worker_id = Column(String(32), ForeignKey("worker_nodes.id", ondelete="CASCADE"), nullable=False, index=True)
    cpu_utilization = Column(Float, nullable=False)
    available_memory_mb = Column(Float, nullable=False)
    memory_utilization = Column(Float, nullable=False)
    active_chunks_count = Column(Integer, nullable=False, default=0)
    status = Column(String(24), nullable=False)
    latency_ms = Column(Float, nullable=True)
    recorded_at = Column(DateTime, default=utc_now, nullable=False, index=True)

    worker = relationship("WorkerNode", back_populates="heartbeats")


class BenchmarkRecord(Base):
    """Single-device vs distributed benchmark comparison record."""

    __tablename__ = "benchmark_records"

    id = Column(String(32), primary_key=True, default=lambda: _short_id("bmk"))
    created_by = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    task_type = Column(String(48), nullable=False)
    parameters_json = Column(Text, nullable=False)

    single_device_time_ms = Column(Float, nullable=False)
    distributed_time_ms = Column(Float, nullable=False)
    worker_count = Column(Integer, nullable=False)
    total_chunks = Column(Integer, nullable=False)
    failed_chunks = Column(Integer, nullable=False, default=0)

    avg_cpu_utilization = Column(Float, nullable=False, default=0.0)
    throughput_chunks_per_sec = Column(Float, nullable=False, default=0.0)
    throughput_ops_per_sec = Column(Float, nullable=False, default=0.0)
    speedup = Column(Float, nullable=False)
    parallel_efficiency = Column(Float, nullable=False)

    single_result_checksum = Column(String(64), nullable=False)
    distributed_result_checksum = Column(String(64), nullable=False)
    results_match = Column(Boolean, nullable=False, default=True)
    worker_contributions_json = Column(Text, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)


class ActivityLog(Base):
    """System-wide audit and operational event feed."""

    __tablename__ = "activity_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(48), nullable=False, index=True)
    severity = Column(String(16), nullable=False, default="info")  # info, success, warning, error
    actor_type = Column(String(24), nullable=False, default="system")
    actor_id = Column(String(64), nullable=True)
    target_id = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
