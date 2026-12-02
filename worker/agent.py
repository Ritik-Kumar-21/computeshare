#!/usr/bin/env python3
"""Standalone ComputeShare 2.0 Worker Agent.

Connects to the coordinator, authenticates using enrollment credentials,
reports real hardware telemetry via psutil, listens for WebSocket dispatch
notifications, executes bounded computational chunks, and handles safe
reconnection and graceful shutdown.
"""

import argparse
import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import signal
import sys
import time
from typing import Any, Dict, Optional

import httpx
import websockets

from config import WorkerConfig
from monitor import collect_live_telemetry, collect_system_profile
from task_handlers import execute_authorized_chunk


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _log(tag: str, message: str) -> None:
    print(f"[{_ts()}] [{tag}] {message}", flush=True)


class ComputeShareWorkerAgent:
    """Async distributed worker agent with HTTPX + WebSocket notification channel."""

    def __init__(self, config: WorkerConfig) -> None:
        self.config = config
        self.worker_id: Optional[str] = None
        self.worker_token: Optional[str] = None
        self.device_secret: Optional[str] = None
        self.active_chunks: int = 0
        self.last_latency_ms: float = 1.0
        self.running: bool = True
        self.wake_event = asyncio.Event()
        self._bg_tasks: list[asyncio.Task] = []
        self.executor = ThreadPoolExecutor(max_workers=max(1, config.max_concurrent_chunks))
        self.client: Optional[httpx.AsyncClient] = None

    def request_shutdown(self) -> None:
        """Signal loops to exit cleanly without cancelling the outer disconnect handler."""
        self.running = False
        self.wake_event.set()
        for t in list(self._bg_tasks):
            if not t.done():
                t.cancel()

    def _worker_headers(self) -> Dict[str, str]:
        headers: Dict[str, str] = {}
        if self.worker_id and self.device_secret:
            headers["X-Worker-Id"] = self.worker_id
            headers["X-Worker-Secret"] = self.device_secret
        if self.worker_token:
            headers["Authorization"] = f"Bearer {self.worker_token}"
        return headers

    async def _obtain_auth_token(self) -> str:
        """Obtain a user access or enrollment JWT to authorize worker registration."""
        if self.config.enrollment_token:
            return self.config.enrollment_token

        if not self.config.email or not self.config.password:
            raise RuntimeError(
                "Worker authentication requires either --token <enrollment_token> or --email and --password"
            )

        assert self.client is not None
        resp = await self.client.post(
            f"{self.config.coordinator_url}/api/auth/login",
            json={"email": self.config.email, "password": self.config.password},
        )
        resp.raise_for_status()
        return resp.json()["access_token"]

    async def register(self) -> None:
        """Authenticate and register this device with the coordinator."""
        assert self.client is not None
        auth_token = await self._obtain_auth_token()
        profile = collect_system_profile()
        device_id = self.config.resolved_device_identifier()

        payload = {
            "device_identifier": device_id,
            "device_name": self.config.device_name,
            "os_name": profile["os_name"],
            "os_version": profile["os_version"],
            "architecture": profile["architecture"],
            "cpu_cores": profile["cpu_cores"],
            "total_memory_mb": profile["total_memory_mb"],
            "available_memory_mb": profile["available_memory_mb"],
            "cpu_utilization": profile["cpu_utilization"],
            "memory_utilization": profile["memory_utilization"],
            "max_concurrent_chunks": self.config.max_concurrent_chunks,
            "agent_version": self.config.agent_version,
        }

        resp = await self.client.post(
            f"{self.config.coordinator_url}/api/workers/register",
            json=payload,
            headers={"Authorization": f"Bearer {auth_token}"},
        )
        resp.raise_for_status()
        data = resp.json()

        self.worker_id = data["worker_id"]
        self.worker_token = data["worker_token"]
        self.device_secret = data["device_secret"]
        self.config.heartbeat_interval_seconds = float(
            data.get("heartbeat_interval_seconds", self.config.heartbeat_interval_seconds)
        )

        _log("CONNECTED", f"Worker registered as '{self.config.device_name}' (ID: {self.worker_id})")
        _log(
            "RESOURCES",
            f"OS={profile['os_name']} {profile['architecture']} | Cores={profile['cpu_cores']} | "
            f"CPU={profile['cpu_utilization']:.1f}% | Free RAM={profile['available_memory_mb']:.0f}/{profile['total_memory_mb']:.0f} MB",
        )

    async def send_heartbeat(self) -> None:
        assert self.client is not None
        telemetry = collect_live_telemetry(active_chunks_count=self.active_chunks)
        t0 = time.perf_counter()
        resp = await self.client.post(
            f"{self.config.coordinator_url}/api/workers/{self.worker_id}/heartbeat",
            json={**telemetry, "latency_ms": self.last_latency_ms},
            headers=self._worker_headers(),
        )
        self.last_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        if resp.status_code in (401, 404):
            _log("AUTH", f"Worker credentials invalid ({resp.status_code}); re-registering...")
            await self.register()
            return
        resp.raise_for_status()

    async def heartbeat_loop(self) -> None:
        while self.running:
            try:
                if self.worker_id:
                    await self.send_heartbeat()
            except httpx.HTTPStatusError as exc:
                _log("HEARTBEAT_WARN", f"Heartbeat HTTP error ({exc.response.status_code}); will retry")
            except Exception as exc:
                _log("HEARTBEAT_WARN", f"Heartbeat connection failed ({exc}); preserving credentials and retrying...")
            await asyncio.sleep(self.config.heartbeat_interval_seconds)

    async def ws_listener_loop(self) -> None:
        """Maintain a WebSocket listener on /ws/workers for instant dispatch wakeups."""
        while self.running:
            if not self.worker_token:
                await asyncio.sleep(1.0)
                continue
            ws_base = self.config.coordinator_url.replace("https://", "wss://").replace("http://", "ws://")
            ws_url = f"{ws_base}/ws/workers?token={self.worker_token}"
            try:
                async with websockets.connect(ws_url, ping_interval=20, ping_timeout=20) as ws:
                    async for raw in ws:
                        if not self.running:
                            break
                        try:
                            msg = json.loads(raw)
                            if msg.get("event") in ("scheduler_dispatch", "task_updated"):
                                self.wake_event.set()
                        except Exception:
                            pass
            except Exception:
                await asyncio.sleep(2.5)

    async def _process_chunk(self, chunk: Dict[str, Any]) -> None:
        chunk_id = chunk["chunk_id"]
        task_id = chunk["task_id"]
        task_type = chunk["task_type"]
        chunk_index = chunk["chunk_index"]
        payload = chunk["payload"]

        self.active_chunks += 1
        _log("TASK_RECEIVED", f"Task={task_id} | Chunk=#{chunk_index} ({chunk_id}) | Type={task_type}")
        _log("PROCESSING", f"Executing bounded handler '{task_type}' on local CPU...")

        loop = asyncio.get_running_loop()
        t0 = time.perf_counter()
        try:
            result = await loop.run_in_executor(
                self.executor,
                execute_authorized_chunk,
                task_type,
                payload,
            )
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            _log("TASK_COMPLETED", f"Chunk #{chunk_index} ({chunk_id}) finished in {elapsed_ms:.1f} ms")

            assert self.client is not None
            resp = await self.client.post(
                f"{self.config.coordinator_url}/api/worker/tasks/{chunk_id}/result",
                json={
                    "task_id": task_id,
                    "result": result,
                    "execution_time_ms": elapsed_ms,
                    "status": "completed",
                },
                headers=self._worker_headers(),
            )
            if resp.status_code in (403, 409):
                _log(
                    "RESULT_IGNORED",
                    f"Chunk #{chunk_index} ({chunk_id}) rejected by coordinator ({resp.status_code}): already completed or reassigned.",
                )
                return
            resp.raise_for_status()
            ver = resp.json()
            _log(
                "RESULT_SUBMITTED",
                f"Chunk #{chunk_index} submitted -> verification={ver.get('verification_status')} "
                f"({ver.get('verification_method', 'checked')})",
            )
        except httpx.HTTPStatusError as exc:
            _log("RESULT_HTTP_WARN", f"Chunk #{chunk_index} ({chunk_id}) submission HTTP {exc.response.status_code}")
        except Exception as exc:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
            _log("TASK_ERROR", f"Chunk #{chunk_index} ({chunk_id}) failed: {exc}")
            try:
                assert self.client is not None
                await self.client.post(
                    f"{self.config.coordinator_url}/api/worker/tasks/{chunk_id}/result",
                    json={
                        "task_id": task_id,
                        "result": {"chunk_index": chunk_index},
                        "execution_time_ms": elapsed_ms,
                        "status": "failed",
                        "error_message": str(exc)[:450],
                    },
                    headers=self._worker_headers(),
                )
            except Exception:
                pass
        finally:
            self.active_chunks = max(0, self.active_chunks - 1)
            self.wake_event.set()

    async def task_poll_loop(self) -> None:
        in_flight: set[asyncio.Task] = set()
        while self.running:
            try:
                if self.worker_id and self.active_chunks < self.config.max_concurrent_chunks:
                    assert self.client is not None
                    resp = await self.client.get(
                        f"{self.config.coordinator_url}/api/worker/tasks",
                        headers=self._worker_headers(),
                    )
                    if resp.status_code == 401:
                        await self.register()
                        continue
                    resp.raise_for_status()
                    chunks = resp.json().get("chunks", [])
                    for ch in chunks:
                        t = asyncio.create_task(self._process_chunk(ch))
                        in_flight.add(t)
                        t.add_done_callback(in_flight.discard)
            except Exception as exc:
                _log("POLL_WARN", f"Task poll error ({exc}); backing off...")
                await asyncio.sleep(2.0)

            self.wake_event.clear()
            try:
                await asyncio.wait_for(self.wake_event.wait(), timeout=self.config.poll_interval_seconds)
            except asyncio.TimeoutError:
                pass

        if in_flight:
            await asyncio.gather(*in_flight, return_exceptions=True)

    async def disconnect_gracefully(self) -> None:
        if self.worker_id and self.client is not None:
            try:
                await self.client.post(
                    f"{self.config.coordinator_url}/api/workers/{self.worker_id}/disconnect",
                    headers=self._worker_headers(),
                    timeout=3.0,
                )
                _log("DISCONNECTED", f"Worker {self.worker_id} disconnected gracefully.")
            except Exception:
                pass

    async def run(self) -> None:
        async with httpx.AsyncClient(timeout=15.0) as client:
            self.client = client
            backoff = 1.0
            while self.running:
                try:
                    await self.register()
                    break
                except Exception as exc:
                    _log("CONNECT_RETRY", f"Cannot reach coordinator ({exc}); retrying in {backoff:.1f}s...")
                    await asyncio.sleep(backoff)
                    backoff = min(10.0, backoff * 1.5)

            if not self.running:
                return

            hb_task = asyncio.create_task(self.heartbeat_loop())
            ws_task = asyncio.create_task(self.ws_listener_loop())
            poll_task = asyncio.create_task(self.task_poll_loop())
            self._bg_tasks = [hb_task, ws_task, poll_task]

            try:
                await asyncio.gather(*self._bg_tasks, return_exceptions=True)
            finally:
                for t in self._bg_tasks:
                    if not t.done():
                        t.cancel()
                await self.disconnect_gracefully()
                self.executor.shutdown(wait=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="ComputeShare 2.0 Standalone Worker Agent")
    parser.add_argument("--coordinator", default=None, help="Coordinator URL (e.g. http://127.0.0.1:8000)")
    parser.add_argument("--token", default=None, help="Signed worker enrollment token from ComputeShare Settings")
    parser.add_argument("--email", default=None, help="User email (alternative to --token)")
    parser.add_argument("--password", default=None, help="User password (alternative to --token)")
    parser.add_argument("--name", default=None, help="Human-readable worker device name")
    parser.add_argument("--device-id", default=None, help="Explicit device identifier")
    parser.add_argument("--concurrency", type=int, default=None, help="Max concurrent chunks (default: 2)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = WorkerConfig.from_env()
    if args.coordinator:
        cfg.coordinator_url = args.coordinator.rstrip("/")
    if args.token:
        cfg.enrollment_token = args.token
    if args.email:
        cfg.email = args.email
    if args.password:
        cfg.password = args.password
    if args.name:
        cfg.device_name = args.name
    if args.device_id:
        cfg.device_identifier = args.device_id
    if args.concurrency:
        cfg.max_concurrent_chunks = max(1, min(16, args.concurrency))

    agent = ComputeShareWorkerAgent(cfg)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def _shutdown(*_sig):
        _log("SHUTDOWN", "Signal received; shutting down worker agent...")
        agent.request_shutdown()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _shutdown)
        except NotImplementedError:
            signal.signal(sig, lambda *_: _shutdown())

    try:
        loop.run_until_complete(agent.run())
    except KeyboardInterrupt:
        pass
    finally:
        loop.close()


if __name__ == "__main__":
    main()
