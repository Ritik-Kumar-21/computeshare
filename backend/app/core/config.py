"""Application configuration and LAN network discovery using Pydantic Settings."""

from functools import lru_cache
from pathlib import Path
import socket
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


# computeshare/ project root (4 levels up from backend/app/core/config.py)
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def get_lan_ip() -> str:
    """Detect the primary LAN IPv4 address of this machine for multi-computer enrollment."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # Does not transmit packets; asks OS routing table for preferred outbound interface
        sock.connect(("10.255.255.255", 1))
        ip = sock.getsockname()[0]
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    finally:
        sock.close()

    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    return "127.0.0.1"


class Settings(BaseSettings):
    """Central configuration for the ComputeShare coordinator."""

    APP_NAME: str = "ComputeShare"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = "development"
    DEBUG: bool = True

    # Bind to all interfaces by default so LAN worker machines can connect
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    PUBLIC_COORDINATOR_URL: str = ""
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"
    CORS_ALLOW_LAN_REGEX: str = (
        r"^https?://(localhost|127\.0\.0\.1|"
        r"192\.168\.\d{1,3}\.\d{1,3}|"
        r"10\.\d{1,3}\.\d{1,3}\.\d{1,3}|"
        r"172\.(1[6-9]|2\d|3[0-1])\.\d{1,3}\.\d{1,3}|"
        r"[a-zA-Z0-9-]+\.local)(:\d+)?$"
    )

    DATABASE_URL: str = f"sqlite:///{(PROJECT_ROOT / 'computeshare.db').as_posix()}"

    SECRET_KEY: str = "computeshare-dev-secret-key-change-me-in-production-dtu-codebuild-2026"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    WORKER_ENROLLMENT_TTL_HOURS: int = 24

    HEARTBEAT_INTERVAL_SECONDS: int = 3
    HEARTBEAT_TIMEOUT_SECONDS: int = 12
    RECOVERY_CHECK_INTERVAL_SECONDS: int = 3
    VERIFICATION_SPOT_CHECK_RATE: float = 0.35
    MAX_CHUNK_RETRIES: int = 3
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = 240

    # Weighted Scheduler Defaults (sum = 1.0)
    SCHEDULER_WEIGHT_CPU: float = 0.35
    SCHEDULER_WEIGHT_MEMORY: float = 0.25
    SCHEDULER_WEIGHT_LOAD: float = 0.25
    SCHEDULER_WEIGHT_RELIABILITY: float = 0.15

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache()
def get_settings() -> Settings:
    return Settings()
