"""WebSocket connection manager for live dashboard, worker, and task streams."""

import asyncio
from collections import defaultdict
import json
from typing import Any, Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """Manages WebSocket subscriptions across channels (/ws/dashboard, /ws/workers, /ws/tasks)."""

    def __init__(self) -> None:
        self.channels: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, channel: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.channels[channel].add(websocket)

    async def disconnect(self, channel: str, websocket: WebSocket) -> None:
        async with self._lock:
            self.channels[channel].discard(websocket)

    async def broadcast(self, channel: str, event_type: str, payload: Dict[str, Any]) -> None:
        message = json.dumps({"event": event_type, "data": payload}, default=str)
        async with self._lock:
            targets = list(self.channels.get(channel, set()))
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self.channels[channel].discard(ws)

    async def broadcast_all(self, event_type: str, payload: Dict[str, Any], channels: tuple[str, ...] = ("dashboard", "workers", "tasks")) -> None:
        for ch in channels:
            await self.broadcast(ch, event_type, payload)


ws_manager = ConnectionManager()


def fire_and_forget_broadcast(
    event_type: str,
    payload: Dict[str, Any],
    channels: tuple[str, ...] = ("dashboard", "workers", "tasks"),
) -> None:
    """Schedule a WebSocket broadcast safely from sync or async contexts."""
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(ws_manager.broadcast_all(event_type, payload, channels))
    except RuntimeError:
        # Called outside an active asyncio loop (e.g., synchronous unit tests)
        pass
