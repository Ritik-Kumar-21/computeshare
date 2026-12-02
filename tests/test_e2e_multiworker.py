"""End-to-end integration test launching a live coordinator + 3 real worker processes.

Verifies:
- 3+ worker processes connecting with real psutil telemetry
- Distributed execution of all 4 workloads matching single-device results
- Real benchmarking (speedup, parallel efficiency, matching checksums)
- Missing-heartbeat worker failure recovery while tasks execute
"""

import os
from pathlib import Path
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

from app.tasks.compute_engine import execute_single_device_task


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_end_to_end_three_workers_and_failover(tmp_path):
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    db_path = tmp_path / "e2e_cluster.db"

    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)
    env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    env["APP_ENV"] = "test"
    env["HOST"] = "127.0.0.1"
    env["PORT"] = str(port)
    env["HEARTBEAT_INTERVAL_SECONDS"] = "2"
    env["HEARTBEAT_TIMEOUT_SECONDS"] = "5"
    env["RECOVERY_CHECK_INTERVAL_SECONDS"] = "1"

    server_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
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

    worker_procs: list[subprocess.Popen] = []

    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as client:
            # Wait for coordinator readiness
            deadline = time.time() + 15.0
            while time.time() < deadline:
                try:
                    r = client.get("/api/health")
                    if r.status_code == 200:
                        break
                except Exception:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("Coordinator failed to start in time")

            # Register user & get enrollment token
            reg = client.post(
                "/api/auth/register",
                json={
                    "full_name": "Cluster Lead",
                    "email": "lead@computeshare.dev",
                    "password": "ClusterPassword99!",
                },
            )
            assert reg.status_code == 201
            user_token = reg.json()["access_token"]
            auth_headers = {"Authorization": f"Bearer {user_token}"}

            enroll = client.post("/api/auth/enrollment-token", headers=auth_headers)
            assert enroll.status_code == 200
            enroll_token = enroll.json()["enrollment_token"]

            # Launch 3 independent standalone worker agent OS processes
            for idx in range(1, 4):
                w_proc = subprocess.Popen(
                    [
                        sys.executable,
                        str(WORKER_SCRIPT),
                        "--coordinator",
                        base_url,
                        "--token",
                        enroll_token,
                        "--name",
                        f"E2E-Worker-{idx}",
                        "--concurrency",
                        "2",
                    ],
                    cwd=str(ROOT_DIR),
                    env=env,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                worker_procs.append(w_proc)

            # Wait until all 3 workers are registered and active
            deadline = time.time() + 15.0
            while time.time() < deadline:
                w_list = client.get("/api/workers", headers=auth_headers).json()
                online = [w for w in w_list if w["status"] in ("online", "idle", "busy")]
                if len(online) == 3:
                    break
                time.sleep(0.3)
            else:
                raise AssertionError(f"Expected 3 online workers, got: {w_list}")

            # Run all 4 distributed workloads across the 3 real workers and verify exact match
            workloads = [
                ("summation", {"start": 1, "end": 300_000, "power": 2}, 6),
                ("prime_count", {"start": 1, "end": 150_000}, 6),
                ("matrix_multiply", {"size": 64, "seed_a": 11, "seed_b": 22, "rounds": 2}, 6),
                ("numerical_simulation", {"simulation_type": "monte_carlo_pi", "iterations": 600_000, "seed": 42}, 6),
            ]

            for ttype, params, n_chunks in workloads:
                resp = client.post(
                    "/api/tasks",
                    headers=auth_headers,
                    json={"task_type": ttype, "parameters": params, "num_chunks": n_chunks},
                )
                assert resp.status_code == 201
                tid = resp.json()["id"]

                t_deadline = time.time() + 20.0
                detail = None
                while time.time() < t_deadline:
                    detail = client.get(f"/api/tasks/{tid}", headers=auth_headers).json()
                    if detail["task"]["status"] == "completed":
                        break
                    time.sleep(0.2)
                assert detail and detail["task"]["status"] == "completed", f"Task {ttype} did not complete: {detail}"

                single_res, _ = execute_single_device_task(ttype, params, num_chunks=n_chunks)
                assert detail["task"]["final_result"]["result_checksum"] == single_res["result_checksum"]
                assert len(detail["task"]["assigned_workers"]) >= 2

            # Execute real live benchmark via API
            bench = client.post(
                "/api/analytics/benchmark",
                headers=auth_headers,
                json={
                    "task_type": "prime_count",
                    "parameters": {"start": 1, "end": 1_500_000},
                    "num_chunks": 9,
                },
                timeout=30.0,
            )
            assert bench.status_code == 200
            b_data = bench.json()
            assert b_data["results_match"] is True
            assert b_data["worker_count"] >= 2
            assert b_data["speedup"] > 0.0
            assert b_data["parallel_efficiency"] > 0.0

            # Simulate sudden hard crash of Worker 1 (SIGKILL without graceful disconnect)
            # while submitting a longer task so recovery engine detects missing heartbeat & reassigns
            heavy = client.post(
                "/api/tasks",
                headers=auth_headers,
                json={
                    "title": "Failover Resilience Task",
                    "task_type": "summation",
                    "parameters": {"start": 1, "end": 4_000_000, "power": 2},
                    "num_chunks": 12,
                },
            )
            assert heavy.status_code == 201
            heavy_id = heavy.json()["id"]

            time.sleep(0.15)
            worker_procs[0].kill()
            worker_procs[0].wait(timeout=5)

            # Task must still complete using surviving workers & recovery engine
            f_deadline = time.time() + 25.0
            final_heavy = None
            while time.time() < f_deadline:
                final_heavy = client.get(f"/api/tasks/{heavy_id}", headers=auth_headers).json()
                if final_heavy["task"]["status"] == "completed":
                    break
                time.sleep(0.25)

            assert final_heavy and final_heavy["task"]["status"] == "completed"

            # Verify crashed worker was marked offline by heartbeat monitor
            w_deadline = time.time() + 10.0
            while time.time() < w_deadline:
                workers_after = client.get("/api/workers", headers=auth_headers).json()
                offline_nodes = [w for w in workers_after if w["status"] == "offline"]
                if offline_nodes:
                    break
                time.sleep(0.3)
            assert any(w["status"] == "offline" for w in workers_after)
    finally:
        for p in worker_procs:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    p.kill()
        if server_proc.poll() is None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()
