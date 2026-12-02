"""Security utilities: password hashing, JWT tokens, worker credentials, and rate limiting."""

from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import threading
import time
from typing import Any, Dict, Optional

import bcrypt
import jwt
from fastapi import HTTPException, Request, status

from app.core.config import get_settings


def utc_now() -> datetime:
    """Return timezone-naive UTC datetime for consistent SQLite timestamp storage."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def generate_device_secret() -> str:
    """Generate a cryptographically random worker device secret."""
    return f"csw_{secrets.token_urlsafe(32)}"


def hash_device_secret(secret: str) -> str:
    """Hash a high-entropy device secret using SHA-256."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()


def verify_device_secret(secret: str, secret_hash: str) -> bool:
    """Constant-time comparison of a worker device secret."""
    if not secret or not secret_hash:
        return False
    candidate = hash_device_secret(secret)
    return hmac.compare_digest(candidate, secret_hash)


def create_access_token(
    subject: str,
    email: str,
    role: str = "user",
    expires_delta: Optional[timedelta] = None,
) -> str:
    """Create a signed JWT access token for a dashboard user."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    )
    payload: Dict[str, Any] = {
        "sub": subject,
        "email": email,
        "role": role,
        "token_type": "access",
        "iat": datetime.now(timezone.utc),
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_enrollment_token(user_id: str, email: str, expires_hours: Optional[int] = None) -> str:
    """Create a short-lived signed JWT used to enroll new worker devices."""
    settings = get_settings()
    ttl = expires_hours or settings.WORKER_ENROLLMENT_TTL_HOURS
    expire = datetime.now(timezone.utc) + timedelta(hours=ttl)
    payload: Dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "token_type": "enrollment",
        "jti": secrets.token_hex(8),
        "iat": datetime.now(timezone.utc),
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_worker_token(worker_id: str, owner_id: str, device_identifier: str) -> str:
    """Create a signed JWT specifically scoped to an authenticated worker node."""
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(days=30)
    payload: Dict[str, Any] = {
        "sub": worker_id,
        "owner_id": owner_id,
        "device_identifier": device_identifier,
        "token_type": "worker",
        "iat": datetime.now(timezone.utc),
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected_type: Optional[str] = None) -> Dict[str, Any]:
    """Decode and validate a JWT token, optionally enforcing token_type."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token",
        ) from exc

    if expected_type and payload.get("token_type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token type; expected {expected_type}",
        )
    return payload


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, max_requests: int = 240, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: Dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit_override: Optional[int] = None) -> None:
        limit = limit_override or self.max_requests
        now = time.monotonic()
        cutoff = now - self.window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please slow down requests.",
                )
            bucket.append(now)


rate_limiter = SlidingWindowRateLimiter(
    max_requests=get_settings().RATE_LIMIT_REQUESTS_PER_MINUTE,
    window_seconds=60,
)


def enforce_rate_limit(request: Request, scope: str = "global", limit: Optional[int] = None) -> None:
    """FastAPI helper to apply per-client rate limiting."""
    settings = get_settings()
    if settings.APP_ENV == "test":
        return
    client_host = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{scope}:{client_host}", limit_override=limit)
