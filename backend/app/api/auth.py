"""Authentication routes: registration, login, session info, and worker enrollment tokens."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_lan_ip, get_settings
from app.core.security import (
    create_access_token,
    create_enrollment_token,
    enforce_rate_limit,
    hash_password,
    utc_now,
    verify_password,
)
from app.database.session import get_db
from app.models.models import User
from app.schemas.schemas import (
    EnrollmentTokenResponse,
    TokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.activity import log_activity


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Create a new ComputeShare user account and return an active JWT session."""
    enforce_rate_limit(request, scope="auth_register", limit=30)
    normalized_email = payload.email.strip().lower()

    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        full_name=payload.full_name.strip(),
        email=normalized_email,
        hashed_password=hash_password(payload.password),
        role="user",
        is_active=True,
        created_at=utc_now(),
        last_login_at=utc_now(),
    )
    db.add(user)
    db.flush()

    log_activity(
        db,
        event_type="auth",
        message=f"New user registered: {user.email}",
        severity="info",
        actor_type="user",
        actor_id=user.id,
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=user.id, email=user.email, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse)
def login_user(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Authenticate an existing user and return a signed JWT."""
    enforce_rate_limit(request, scope="auth_login", limit=45)
    normalized_email = payload.email.strip().lower()

    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is disabled",
        )

    user.last_login_at = utc_now()
    log_activity(
        db,
        event_type="auth",
        message=f"User signed in: {user.email}",
        severity="info",
        actor_type="user",
        actor_id=user.id,
        target_id=user.id,
    )
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=user.id, email=user.email, role=user.role)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES,
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return UserResponse.model_validate(current_user)


@router.post("/enrollment-token", response_model=EnrollmentTokenResponse)
def create_worker_enrollment_token(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Issue a signed enrollment token so external worker agents on LAN or internet can register securely."""
    settings = get_settings()
    token = create_enrollment_token(current_user.id, current_user.email)

    forwarded_proto = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    forwarded_host = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip()
    scheme = forwarded_proto or request.url.scheme or "http"
    port = request.url.port or settings.PORT
    local_url = f"http://127.0.0.1:{port}"

    if settings.PUBLIC_COORDINATOR_URL:
        public_url = settings.PUBLIC_COORDINATOR_URL.rstrip("/")
    elif forwarded_host and not any(h in forwarded_host for h in ("127.0.0.1", "localhost", "0.0.0.0")):
        public_url = f"{scheme}://{forwarded_host}"
    else:
        req_host = (request.url.hostname or "").lower()
        if req_host and req_host not in ("127.0.0.1", "localhost", "0.0.0.0"):
            host_port = f":{port}" if port not in (80, 443) else ""
            public_url = f"{scheme}://{req_host}{host_port}"
        else:
            lan_ip = get_lan_ip()
            public_url = f"{scheme}://{lan_ip}:{port}"

    cli_cmd = f"python worker/agent.py --coordinator {public_url} --token {token}"
    local_cli_cmd = f"python worker/agent.py --coordinator {local_url} --token {token}"
    return EnrollmentTokenResponse(
        enrollment_token=token,
        expires_in_hours=settings.WORKER_ENROLLMENT_TTL_HOURS,
        coordinator_url=public_url,
        local_coordinator_url=local_url,
        cli_command=cli_cmd,
        local_cli_command=local_cli_cmd,
    )
