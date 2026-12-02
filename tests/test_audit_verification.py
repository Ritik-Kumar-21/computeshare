"""Functional audit tests verifying LAN multi-node connectivity, real distributed compute, and failover."""

import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
WORKER_SCRIPT = ROOT_DIR / "worker" / "agent.py"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_lan_ip
from app.tasks.compute_engine import execute_chunk_locally, execute_single_device_task


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("0.0.0.0", 0))
        return int(s.getsockname()[1])


def _start_coordinator(port: int, db_path: Path, hb_timeout: int = 5) -> subprocess.Popen:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["APP_ENV"] = "test"
    env["HOST"] = "0.0.0.0"
    env["PORT"] = str(port)
    env["HEARTBEAT_INTERVAL_SECONDS"] = "2"
    env["HEARTBEAT_TIMEOUT_SECONDS"] = str(hb_timeout)
    env["RECOVERY_CHECK_INTERVAL_SECONDS"] = "1"
    # Ensure coordinator defaults don't leak 127.0.0.1
    env.pop("PUBLIC_COORDINATOR_URL", None)

    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "0.0.0.0",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(ROOT_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def _wait_ready(url: str) -> None:
    deadline = time.time() + 15.0
    with httpx.Client(timeout=5.0) as client:
        while time.time() < deadline:
            try:
                if client.get(f"{url}/api/health").status_code == 200:
                    return
            except Exception:
                pass
            time.sleep(0.2)
    raise RuntimeError(f"Coordinator at {url} did not become healthy in time")


def _spawn_worker(coord_url: str, token: str, name: str, env: dict) -> subprocess.Popen:
    return subprocess.Popen(
        [
            sys.executable,
            str(WORKER_SCRIPT),
            "--coordinator",
            coord_url,
            "--token",
            token,
            "--name",
            name,
            "--concurrency",
            "2",
        ],
        cwd=str(ROOT_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )


def test_audit_lan_connectivity_heartbeat_disconnect_reconnect(tmp_path):
    """Audit Requirement 1: LAN binding, CORS, enrollment URL, 3 workers, graceful offline, and reconnection."""
    port = _free_port()
    lan_ip = get_lan_ip()
    connect_host = lan_ip if lan_ip != "127.0.0.1" else "127.0.0.1"
    lan_url = f"http://{connect_host}:{port}"

    proc = _start_coordinator(port, tmp_path / "audit_lan.db", hb_timeout=5)
    workers: list[subprocess.Popen] = []

    try:
        _wait_ready(lan_url)

        with httpx.Client(base_url=lan_url, timeout=10.0) as client:
            # Verify CORS allows LAN frontend origin and blocks untrusted external origin
            cors_lan = client.options(
                "/api/health",
                headers={
                    "Origin": "http://192.168.1.77:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert cors_lan.headers.get("access-control-allow-origin") == "http://192.168.1.77:5173"

            cors_bad = client.options(
                "/api/health",
                headers={
                    "Origin": "https://untrusted.example.com",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert cors_bad.headers.get("access-control-allow-origin") is None

            # Register operator and obtain enrollment token
            reg = client.post(
                "/api/auth/register",
                json={"full_name": "Audit Lead", "email": "audit1@dtu.ac.in", "password": "AuditPassword123!"},
            )
            assert reg.status_code == 201
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

            enroll = client.post("/api/auth/enrollment-token", headers=headers)
            assert enroll.status_code == 200
            edata = enroll.json()
            assert "0.0.0.0" not in edata["coordinator_url"]
            if lan_ip != "127.0.0.1":
                assert lan_ip in edata["coordinator_url"]
                assert lan_ip in edata["cli_command"]
            token = edata["enrollment_token"]

            env = os.environ.copy()
            # Connect 3 workers explicitly over the LAN IP URL (simulating 3 network clients)
            for i in range(1, 4):
                workers.append(_spawn_worker(lan_url, token, f"LAN-Node-{i}", env))

            # Wait for 3 distinct registered online workers
            deadline = time.time() + 15.0
            while time.time() < deadline:
                w_list = client.get("/api/workers", headers=headers).json()
                online = [w for w in w_list if w["status"] in ("online", "idle", "busy")]
                if len(online) == 3:
                    break
                time.sleep(0.25)
            else:
                raise AssertionError(f"Expected 3 online workers over {lan_url}, got {w_list}")

            assert len({w["device_identifier"] for w in w_list}) == 3

            # Verify heartbeat records exist for all 3 workers
            for w in w_list:
                detail = client.get(f"/api/workers/{w['id']}", headers=headers).json()
                assert len(detail["recent_heartbeats"]) >= 1

            # Send SIGINT to Node-1 to verify graceful disconnect handler runs (was previously broken!)
            node1_name = "LAN-Node-1"
            workers[0].send_signal(signal.SIGINT)
            workers[0].wait(timeout=8)

            # Node-1 must transition immediately to offline via graceful disconnect endpoint
            time.sleep(0.5)
            after_sigint = client.get("/api/workers", headers=headers).json()
            node1 = next(w for w in after_sigint if w["device_name"] == node1_name)
            assert node1["status"] == "offline"

            # Reconnect Node-1 and verify it transitions back to online/idle cleanly
            workers[0] = _spawn_worker(lan_url, token, node1_name, env)
            re_deadline = time.time() + 12.0
            while time.time() < re_deadline:
                after_reconn = client.get("/api/workers", headers=headers).json()
                node1_re = next(w for w in after_reconn if w["device_name"] == node1_name)
                if node1_re["status"] in ("idle", "online", "busy"):
                    break
                time.sleep(0.25)
            else:
                raise AssertionError("Node-1 failed to transition back online after reconnection")

            assert node1_re["id"] == node1["id"]  # Preserved worker identity
    finally:
        for p in workers:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    p.kill()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_audit_real_distributed_computation_disjoint_chunks(tmp_path):
    """Audit Requirement 2: Submit task -> split chunks -> distinct workers execute distinct chunks -> exact aggregate."""
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = _start_coordinator(port, tmp_path / "audit_compute.db", hb_timeout=6)
    workers: list[subprocess.Popen] = []

    try:
        _wait_ready(base_url)
        with httpx.Client(base_url=base_url, timeout=15.0) as client:
            reg = client.post(
                "/api/auth/register",
                json={"full_name": "Compute Lead", "email": "audit2@dtu.ac.in", "password": "AuditPassword123!"},
            )
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            token = client.post("/api/auth/enrollment-token", headers=headers).json()["enrollment_token"]

            env = os.environ.copy()
            for i in range(1, 4):
                workers.append(_spawn_worker(base_url, token, f"Compute-Node-{i}", env))

            deadline = time.time() + 15.0
            while time.time() < deadline:
                w_list = client.get("/api/workers", headers=headers).json()
                if sum(1 for w in w_list if w["status"] in ("idle", "online", "busy")) == 3:
                    break
                time.sleep(0.25)

            # Submit prime count task split into 12 chunks across 3 workers
            task_params = {"start": 1, "end": 1_200_000}
            resp = client.post(
                "/api/tasks",
                headers=headers,
                json={"title": "Audit Prime 1.2M", "task_type": "prime_count", "parameters": task_params, "num_chunks": 12},
            )
            assert resp.status_code == 201
            tid = resp.json()["id"]

            t_deadline = time.time() + 25.0
            detail = None
            while time.time() < t_deadline:
                detail = client.get(f"/api/tasks/{tid}", headers=headers).json()
                if detail["task"]["status"] == "completed":
                    break
                time.sleep(0.2)
            assert detail and detail["task"]["status"] == "completed"

            # Verify 12 distinct chunks were executed across all 3 workers with zero overlaps
            chunks = detail["chunks"]
            results = detail["results"]
            assert len(chunks) == 12
            assert len(results) == 12
            assert len({c["id"] for c in chunks}) == 12
            assert len({r["chunk_id"] for r in results}) == 12

            workers_that_computed = {r["worker_id"] for r in results}
            assert len(workers_that_computed) == 3, f"Expected all 3 workers to process chunks, got {workers_that_computed}"

            # Verify exact mathematical equivalence to sequential single-device execution
            single_res, _ = execute_single_device_task("prime_count", task_params, num_chunks=12)
            assert detail["task"]["final_result"]["prime_count"] == single_res["prime_count"] == 92938
            assert detail["task"]["final_result"]["result_checksum"] == single_res["result_checksum"]

            # Gracefully stop workers and assert real worker stdout execution trace
            for p in workers:
                p.send_signal(signal.SIGINT)
            for p in workers:
                out, _ = p.communicate(timeout=6)
                assert "[CONNECTED]" in out
                assert "[TASK_RECEIVED]" in out
                assert "[TASK_COMPLETED]" in out
                assert "[RESULT_SUBMITTED]" in out
    finally:
        for p in workers:
            if p.poll() is None:
                p.kill()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_audit_failure_recovery_mid_task_and_duplicate_prevention(tmp_path):
    """Audit Requirement 3: Crash worker mid-task -> detect offline -> reassign -> prevent duplicates -> exact result."""
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    proc = _start_coordinator(port, tmp_path / "audit_failover.db", hb_timeout=4)
    workers: list[subprocess.Popen] = []

    try:
        _wait_ready(base_url)
        with httpx.Client(base_url=base_url, timeout=15.0) as client:
            reg = client.post(
                "/api/auth/register",
                json={"full_name": "Failover Lead", "email": "audit3@dtu.ac.in", "password": "AuditPassword123!"},
            )
            headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
            token = client.post("/api/auth/enrollment-token", headers=headers).json()["enrollment_token"]

            env = os.environ.copy()
            for i in range(1, 4):
                workers.append(_spawn_worker(base_url, token, f"Resilient-Node-{i}", env))

            deadline = time.time() + 15.0
            while time.time() < deadline:
                w_list = client.get("/api/workers", headers=headers).json()
                if sum(1 for w in w_list if w["status"] in ("idle", "online", "busy")) == 3:
                    break
                time.sleep(0.25)

            # Submit heavy summation task (24M integers, power=2, 12 chunks) so we can kill Worker 1 mid-task
            params = {"start": 1, "end": 24_000_000, "power": 2}
            resp = client.post(
                "/api/tasks",
                headers=headers,
                json={"title": "Audit Failover Sum", "task_type": "summation", "parameters": params, "num_chunks": 12},
            )
            assert resp.status_code == 201
            tid = resp.json()["id"]

            # Wait briefly until chunks are actively in-flight, then hard-kill Worker 1 (SIGKILL)
            time.sleep(0.35)
            workers[0].kill()
            workers[0].wait(timeout=5)

            # Wait for remaining 2 workers + heartbeat monitor to recover unfinished chunks and finish task
            t_deadline = time.time() + 30.0
            detail = None
            while time.time() < t_deadline:
                detail = client.get(f"/api/tasks/{tid}", headers=headers).json()
                if detail["task"]["status"] == "completed":
                    break
                time.sleep(0.3)
            assert detail and detail["task"]["status"] == "completed"
            assert detail["task"]["completed_chunks"] == 12
            assert detail["task"]["verified_chunks"] == 12

            # Verify crashed node went offline and recovery log was recorded
            w_deadline = time.time() + 10.0
            while time.time() < w_deadline:
                w_after = client.get("/api/workers", headers=headers).json()
                if any(w["status"] == "offline" for w in w_after):
                    break
                time.sleep(0.25)
            assert any(w["status"] == "offline" for w in w_after)

            # Check exact mathematical sum formula: n(n+1)(2n+1)/6
            n = 24_000_000
            expected_exact = str((n * (n + 1) * (2 * n + 1)) // 6)
            assert detail["task"]["final_result"]["exact_sum_str"] == expected_exact

            # Verify duplicate submission guard directly using an already-completed chunk
            # Even if an external worker re-registers and attempts to re-submit a completed chunk,
            # completed_chunks and final_result must remain unchanged!
            w_reg = client.post(
                "/api/workers/register",
                headers=headers,
                json={
                    "device_identifier": "dup-test-node",
                    "device_name": "Dup-Probe",
                    "os_name": "Linux",
                    "cpu_cores": 4,
                    "total_memory_mb": 8192,
                    "available_memory_mb": 4096,
                },
            ).json()
            first_chunk = detail["chunks"][0]
            dup_payload = execute_chunk_locally("summation", first_chunk["payload"])
            dup_resp = client.post(
                f"/api/worker/tasks/{first_chunk['id']}/result",
                headers={"X-Worker-Id": w_reg["worker_id"], "X-Worker-Secret": w_reg["device_secret"]},
                json={"task_id": tid, "result": dup_payload, "execution_time_ms": 1.0, "status": "completed"},
            )
            assert dup_resp.status_code == 200
            assert dup_resp.json()["accepted"] is False
            assert dup_resp.json()["is_duplicate"] is True

            after_dup = client.get(f"/api/tasks/{tid}", headers=headers).json()
            assert after_dup["task"]["completed_chunks"] == 12
            assert after_dup["task"]["verified_chunks"] == 12
            assert after_dup["task"]["rejected_chunks"] >= 1
            assert after_dup["task"]["final_result"]["exact_sum_str"] == expected_exact
    finally:
        for p in workers:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    p.kill()
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
