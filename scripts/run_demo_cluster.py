#!/usr/bin/env python3
"""Helper launcher to run the ComputeShare Coordinator + N Worker Agents for live demos.

Usage:
  .venv/bin/python scripts/run_demo_cluster.py --workers 4
"""

import argparse
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

import httpx


ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT / "backend"
WORKER_SCRIPT = ROOT / "worker" / "agent.py"


def main() -> None:
    parser = argparse.ArgumentParser(description="Launch ComputeShare Coordinator + Worker Agents")
    parser.add_argument("--workers", type=int, default=4, help="Number of local worker processes to spawn")
    parser.add_argument("--host", default="0.0.0.0", help="Coordinator bind host (0.0.0.0 enables LAN workers)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--email", default="demo@computeshare.dev")
    parser.add_argument("--password", default="ComputeShare2026!")
    parser.add_argument("--name", default="DTU Demo Operator")
    args = parser.parse_args()

    local_connect_host = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    coord_url = f"http://{local_connect_host}:{args.port}"
    sys.path.insert(0, str(BACKEND_DIR))
    from app.core.config import get_lan_ip
    lan_ip = get_lan_ip()
    lan_url = f"http://{lan_ip}:{args.port}"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(BACKEND_DIR)

    print(f"[CLUSTER] Starting ComputeShare Coordinator at {coord_url} ...")
    coord_proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            args.host,
            "--port",
            str(args.port),
        ],
        cwd=str(ROOT),
        env=env,
    )

    worker_procs: list[subprocess.Popen] = []

    def cleanup(*_args):
        print("\n[CLUSTER] Stopping workers and coordinator...")
        for p in worker_procs:
            if p.poll() is None:
                p.terminate()
        for p in worker_procs:
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                p.kill()
        if coord_proc.poll() is None:
            coord_proc.terminate()
            try:
                coord_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                coord_proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, cleanup)
    signal.signal(signal.SIGTERM, cleanup)

    # Wait for coordinator health
    with httpx.Client(base_url=coord_url, timeout=5.0) as client:
        for _ in range(40):
            try:
                if client.get("/api/health").status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        else:
            print("[CLUSTER] ERROR: Coordinator did not start in time.")
            cleanup()

        # Ensure demo user exists (register or login)
        reg = client.post(
            "/api/auth/register",
            json={"full_name": args.name, "email": args.email, "password": args.password},
        )
        if reg.status_code == 201:
            access_token = reg.json()["access_token"]
            print(f"[CLUSTER] Created operator account: {args.email}")
        else:
            login = client.post(
                "/api/auth/login",
                json={"email": args.email, "password": args.password},
            )
            login.raise_for_status()
            access_token = login.json()["access_token"]
            print(f"[CLUSTER] Signed in as existing operator: {args.email}")

        enroll = client.post(
            "/api/auth/enrollment-token",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        enroll.raise_for_status()
        enroll_token = enroll.json()["enrollment_token"]

    print(f"[CLUSTER] Spawning {args.workers} standalone worker agent(s)...")
    for i in range(1, args.workers + 1):
        w_proc = subprocess.Popen(
            [
                sys.executable,
                str(WORKER_SCRIPT),
                "--coordinator",
                coord_url,
                "--token",
                enroll_token,
                "--name",
                f"ComputeNode-{i:02d}",
                "--concurrency",
                "2",
            ],
            cwd=str(ROOT),
            env=env,
        )
        worker_procs.append(w_proc)

    print("\n" + "=" * 68)
    print(f"ComputeShare 2.0 Cluster Running!")
    print(f"  Local Coordinator : {coord_url}")
    print(f"  LAN Coordinator   : {lan_url}")
    print(f"  Frontend Dev      : cd frontend && npm run dev  (http://{lan_ip}:5173)")
    print(f"  Demo Login        : {args.email}  /  {args.password}")
    print(f"  Active Workers    : {args.workers} local worker agents")
    print("Press Ctrl+C to shut down the cluster cleanly.")
    print("=" * 68 + "\n")

    while True:
        time.sleep(1.0)
        if coord_proc.poll() is not None:
            print("[CLUSTER] Coordinator exited unexpectedly.")
            cleanup()


if __name__ == "__main__":
    main()
