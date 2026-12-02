"""Pydantic v2 request and response schemas for ComputeShare API."""

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


# ---------------------------------------------------------------------------
# Authentication Schemas
# ---------------------------------------------------------------------------


class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    full_name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: Optional[datetime] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserResponse


class EnrollmentTokenResponse(BaseModel):
    enrollment_token: str
    expires_in_hours: int
    coordinator_url: str
    local_coordinator_url: str
    cli_command: str
    local_cli_command: str


# ---------------------------------------------------------------------------
# Worker Node Schemas
# ---------------------------------------------------------------------------


class WorkerRegisterRequest(BaseModel):
    device_identifier: str = Field(..., min_length=3, max_length=128)
    device_name: str = Field(..., min_length=2, max_length=120)
    os_name: str = Field(..., min_length=2, max_length=64)
    os_version: Optional[str] = Field(default=None, max_length=128)
    architecture: Optional[str] = Field(default=None, max_length=64)
    cpu_cores: int = Field(..., ge=1, le=512)
    total_memory_mb: float = Field(..., ge=128.0, le=10_000_000.0)
    available_memory_mb: float = Field(..., ge=16.0, le=10_000_000.0)
    cpu_utilization: float = Field(default=0.0, ge=0.0, le=100.0)
    memory_utilization: float = Field(default=0.0, ge=0.0, le=100.0)
    max_concurrent_chunks: int = Field(default=2, ge=1, le=32)
    agent_version: str = Field(default="2.0.0", max_length=32)


class WorkerRegisterResponse(BaseModel):
    worker_id: str
    device_identifier: str
    device_name: str
    worker_token: str
    device_secret: str
    heartbeat_interval_seconds: int
    status: str


class WorkerHeartbeatRequest(BaseModel):
    cpu_utilization: float = Field(..., ge=0.0, le=100.0)
    available_memory_mb: float = Field(..., ge=0.0, le=10_000_000.0)
    memory_utilization: float = Field(..., ge=0.0, le=100.0)
    active_chunks_count: int = Field(default=0, ge=0, le=128)
    status: Literal["online", "busy", "idle", "error"] = "online"
    latency_ms: Optional[float] = Field(default=None, ge=0.0, le=60_000.0)


class WorkerNodeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    device_identifier: str
    device_name: str
    os_name: str
    os_version: Optional[str] = None
    architecture: Optional[str] = None
    cpu_cores: int
    total_memory_mb: float
    available_memory_mb: float
    cpu_utilization: float
    memory_utilization: float
    status: str
    ip_address: Optional[str] = None
    agent_version: Optional[str] = None
    max_concurrent_chunks: int
    active_chunks_count: int
    completed_chunks_count: int
    failed_chunks_count: int
    rejected_chunks_count: int
    reliability_score: float
    last_score: float
    last_score_reason: Optional[str] = None
    last_heartbeat_at: datetime
    registered_at: datetime
    disconnected_at: Optional[datetime] = None


class WorkerHeartbeatPoint(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cpu_utilization: float
    available_memory_mb: float
    memory_utilization: float
    active_chunks_count: int
    status: str
    latency_ms: Optional[float] = None
    recorded_at: datetime


class WorkerDetailResponse(BaseModel):
    worker: WorkerNodeResponse
    recent_heartbeats: List[WorkerHeartbeatPoint]
    recent_assignments: List[Dict[str, Any]]


# ---------------------------------------------------------------------------
# Task & Chunk Schemas
# ---------------------------------------------------------------------------

TaskType = Literal["summation", "prime_count", "matrix_multiply", "numerical_simulation"]


class TaskCreateRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=160)
    task_type: TaskType
    parameters: Dict[str, Any] = Field(default_factory=dict)
    num_chunks: Optional[int] = Field(default=None, ge=1, le=64)

    @field_validator("parameters")
    @classmethod
    def validate_parameters_dict(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        # Reject any unexpected executable keys or deep nesting
        forbidden = {"code", "script", "command", "shell", "exec", "eval"}
        for key in v:
            if str(key).lower() in forbidden:
                raise ValueError(f"Forbidden parameter key: {key}")
        return v


class TaskChunkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    chunk_index: int
    payload: Dict[str, Any]
    status: str
    assigned_worker_id: Optional[str] = None
    retry_count: int
    max_retries: int
    estimated_cost: float
    execution_time_ms: Optional[float] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class TaskResultRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    chunk_id: str
    worker_id: str
    result: Dict[str, Any]
    result_checksum: str
    execution_time_ms: float
    verification_status: str
    verification_method: str
    recomputed_match: Optional[bool] = None
    verification_notes: Optional[str] = None
    is_duplicate: bool
    submitted_at: datetime
    verified_at: Optional[datetime] = None


class TaskAssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    chunk_id: str
    worker_id: str
    scheduler_score: float
    score_breakdown: Dict[str, Any]
    selection_reason: str
    status: str
    assigned_at: datetime


class ComputationalTaskResponse(BaseModel):
    id: str
    created_by: str
    title: str
    task_type: str
    parameters: Dict[str, Any]
    status: str
    total_chunks: int
    completed_chunks: int
    failed_chunks: int
    verified_chunks: int
    rejected_chunks: int
    progress_percent: float
    assigned_workers: List[str]
    final_result: Optional[Dict[str, Any]] = None
    verification_summary: Optional[Dict[str, Any]] = None
    estimated_complexity: float
    execution_time_ms: Optional[float] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class ComputationalTaskDetailResponse(BaseModel):
    task: ComputationalTaskResponse
    chunks: List[TaskChunkResponse]
    assignments: List[TaskAssignmentResponse]
    results: List[TaskResultRecordResponse]


class WorkerChunkPollResponse(BaseModel):
    chunks: List[Dict[str, Any]]
    server_time: datetime


class WorkerChunkResultSubmit(BaseModel):
    task_id: str = Field(..., min_length=4, max_length=64)
    result: Dict[str, Any]
    execution_time_ms: float = Field(..., ge=0.0, le=3_600_000.0)
    status: Literal["completed", "failed"] = "completed"
    error_message: Optional[str] = Field(default=None, max_length=500)


# ---------------------------------------------------------------------------
# Benchmark & Analytics Schemas
# ---------------------------------------------------------------------------


class BenchmarkRunRequest(BaseModel):
    task_type: TaskType = "prime_count"
    parameters: Dict[str, Any] = Field(default_factory=dict)
    num_chunks: Optional[int] = Field(default=None, ge=2, le=32)


class BenchmarkRecordResponse(BaseModel):
    id: str
    task_type: str
    parameters: Dict[str, Any]
    single_device_time_ms: float
    distributed_time_ms: float
    worker_count: int
    total_chunks: int
    failed_chunks: int
    avg_cpu_utilization: float
    throughput_chunks_per_sec: float
    throughput_ops_per_sec: float
    speedup: float
    parallel_efficiency: float
    single_result_checksum: str
    distributed_result_checksum: str
    results_match: bool
    worker_contributions: List[Dict[str, Any]]
    notes: Optional[str] = None
    created_at: datetime


class SchedulerConfigUpdate(BaseModel):
    weight_cpu: float = Field(..., ge=0.0, le=1.0)
    weight_memory: float = Field(..., ge=0.0, le=1.0)
    weight_load: float = Field(..., ge=0.0, le=1.0)
    weight_reliability: float = Field(..., ge=0.0, le=1.0)
