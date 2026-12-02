"""Authenticated WebSocket endpoints for live dashboard, worker, and task feeds."""

import json
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status

from app.core.security import decode_token
from app.database.session import SessionLocal
from app.models.models import User, WorkerNode
from app.services.ws_manager import ws_manager


router = APIRouter(tags=["WebSockets"])


def _authorize_ws_token(token: Optional[str], allow_worker: bool = False) -> Optional[str]:
    if not token:
        return None
    try:
        payload = decode_token(token)
    except HTTPException:
        return None

    ttype = payload.get("token_type")
    sub = payload.get("sub")
    if not sub:
        return None

    db = SessionLocal()
    try:
        if ttype == "access":
            user = db.query(User).filter(User.id == sub, User.is_active.is_(True)).first()
            return f"user:{user.id}" if user else None
        if allow_worker and ttype == "worker":
            worker = db.query(WorkerNode).filter(WorkerNode.id == sub).first()
            return f"worker:{worker.id}" if worker else None
        return None
    finally:
        db.close()


async def _handle_ws_loop(channel: str, websocket: WebSocket, token: Optional[str], allow_worker: bool = False) -> None:
    actor = _authorize_ws_token(token, allow_worker=allow_worker)
    if not actor:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Unauthorized WebSocket token")
        return

    await ws_manager.connect(channel, websocket)
    try:
        await websocket.send_text(
            json.dumps({"event": "connected", "data": {"channel": channel, "actor": actor}})
        )
        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_text(json.dumps({"event": "pong", "data": {"channel": channel}}))
    except WebSocketDisconnect:
        await ws_manager.disconnect(channel, websocket)
    except Exception:
        await ws_manager.disconnect(channel, websocket)


@router.websocket("/ws/dashboard")
async def ws_dashboard(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    await _handle_ws_loop("dashboard", websocket, token, allow_worker=False)


@router.websocket("/ws/workers")
async def ws_workers(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    await _handle_ws_loop("workers", websocket, token, allow_worker=True)


@router.websocket("/ws/tasks")
async def ws_tasks(websocket: WebSocket, token: Optional[str] = Query(default=None)):
    await _handle_ws_loop("tasks", websocket, token, allow_worker=False)
