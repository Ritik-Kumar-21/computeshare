"""Activity logging helper for audit trail and real-time feed."""

import json
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from app.core.security import utc_now
from app.models.models import ActivityLog
from app.services.ws_manager import fire_and_forget_broadcast


def log_activity(
    db: Session,
    event_type: str,
    message: str,
    severity: str = "info",
    actor_type: str = "system",
    actor_id: Optional[str] = None,
    target_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> ActivityLog:
    """Persist an ActivityLog entry and broadcast it over WebSockets."""
    entry = ActivityLog(
        event_type=event_type,
        severity=severity,
        actor_type=actor_type,
        actor_id=actor_id,
        target_id=target_id,
        message=message,
        details_json=json.dumps(details or {}, default=str),
        created_at=utc_now(),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    else:
        db.flush()

    fire_and_forget_broadcast(
        "activity_event",
        {
            "id": entry.id,
            "event_type": entry.event_type,
            "severity": entry.severity,
            "actor_type": entry.actor_type,
            "actor_id": entry.actor_id,
            "target_id": entry.target_id,
            "message": entry.message,
            "details": details or {},
            "created_at": entry.created_at.isoformat(),
        },
        channels=("dashboard",),
    )
    return entry
