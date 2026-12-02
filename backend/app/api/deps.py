"""FastAPI dependencies for user and worker authentication."""

from typing import Optional, Tuple

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_token, verify_device_secret
from app.database.session import get_db
from app.models.models import User, WorkerNode


bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate dashboard/API user from Bearer JWT access token."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication bearer token",
        )
    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = payload.get("sub")
    user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive",
        )
    return user


def get_enrollment_owner(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate worker registration using either a user access JWT or a signed enrollment JWT."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Worker registration requires a valid user or enrollment token",
        )
    payload = decode_token(credentials.credentials)
    token_type = payload.get("token_type")
    if token_type not in ("access", "enrollment"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token must be a user access token or worker enrollment token",
        )
    user = db.query(User).filter(User.id == payload.get("sub"), User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Owner account not found or inactive",
        )
    return user


def get_current_worker(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_worker_id: Optional[str] = Header(default=None, alias="X-Worker-Id"),
    x_worker_secret: Optional[str] = Header(default=None, alias="X-Worker-Secret"),
    db: Session = Depends(get_db),
) -> WorkerNode:
    """Authenticate a worker node via X-Worker-Id + X-Worker-Secret or worker Bearer JWT."""
    if x_worker_id and x_worker_secret:
        worker = db.query(WorkerNode).filter(WorkerNode.id == x_worker_id).first()
        if not worker or not verify_device_secret(x_worker_secret, worker.device_secret_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid worker device credentials",
            )
        return worker

    if credentials and credentials.credentials:
        payload = decode_token(credentials.credentials, expected_type="worker")
        worker_id = payload.get("sub")
        worker = db.query(WorkerNode).filter(WorkerNode.id == worker_id).first()
        if not worker:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Worker node not found",
            )
        return worker

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing worker authentication credentials",
    )


def get_user_or_worker_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    x_worker_id: Optional[str] = Header(default=None, alias="X-Worker-Id"),
    x_worker_secret: Optional[str] = Header(default=None, alias="X-Worker-Secret"),
    db: Session = Depends(get_db),
) -> Tuple[Optional[User], Optional[WorkerNode]]:
    """Allow either an authenticated user or the authenticated worker itself."""
    if x_worker_id and x_worker_secret:
        worker = db.query(WorkerNode).filter(WorkerNode.id == x_worker_id).first()
        if worker and verify_device_secret(x_worker_secret, worker.device_secret_hash):
            return None, worker
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid worker credentials")

    if credentials and credentials.credentials:
        payload = decode_token(credentials.credentials)
        ttype = payload.get("token_type")
        if ttype == "access":
            user = db.query(User).filter(User.id == payload.get("sub"), User.is_active.is_(True)).first()
            if user:
                return user, None
        elif ttype == "worker":
            worker = db.query(WorkerNode).filter(WorkerNode.id == payload.get("sub")).first()
            if worker:
                return None, worker

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required",
    )
