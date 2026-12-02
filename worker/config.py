"""Configuration for the standalone ComputeShare worker agent."""

from dataclasses import dataclass
import hashlib
import os
import socket
import uuid


@dataclass
class WorkerConfig:
    coordinator_url: str
    enrollment_token: str | None = None
    email: str | None = None
    password: str | None = None
    device_name: str = socket.gethostname()
    device_identifier: str | None = None
    max_concurrent_chunks: int = 2
    heartbeat_interval_seconds: float = 3.0
    poll_interval_seconds: float = 0.6
    agent_version: str = "2.0.0"

    def resolved_device_identifier(self) -> str:
        if self.device_identifier:
            return self.device_identifier
        # Deterministic per-host + per-device-name identifier so multiple named local agents have distinct IDs
        raw = f"{socket.gethostname()}:{uuid.getnode()}:{self.device_name}"
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
        return f"dev-{digest}"

    @classmethod
    def from_env(cls) -> "WorkerConfig":
        return cls(
            coordinator_url=os.getenv("COMPUTESHARE_COORDINATOR", "http://127.0.0.1:8000").rstrip("/"),
            enrollment_token=os.getenv("COMPUTESHARE_TOKEN") or None,
            email=os.getenv("COMPUTESHARE_EMAIL") or None,
            password=os.getenv("COMPUTESHARE_PASSWORD") or None,
            device_name=os.getenv("COMPUTESHARE_DEVICE_NAME", socket.gethostname()),
            device_identifier=os.getenv("COMPUTESHARE_DEVICE_ID") or None,
            max_concurrent_chunks=int(os.getenv("COMPUTESHARE_MAX_CHUNKS", "2")),
            heartbeat_interval_seconds=float(os.getenv("COMPUTESHARE_HEARTBEAT_SEC", "3.0")),
            poll_interval_seconds=float(os.getenv("COMPUTESHARE_POLL_SEC", "0.6")),
        )
