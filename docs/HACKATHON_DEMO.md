# CodeBuild 2.0 Hackathon Demonstration Guide

Follow this 5-minute demonstration flow to showcase **ComputeShare 2.0** cleanly to hackathon judges.

## 1. Launch Coordinator + 4 Worker Processes

Terminal 1 (Coordinator + 4 local worker agents):
```bash
cd /Users/ritikchauhan/.gemini/antigravity/scratch/computeshare
.venv/bin/python scripts/run_demo_cluster.py --workers 4
```

Terminal 2 (React Frontend):
```bash
cd /Users/ritikchauhan/.gemini/antigravity/scratch/computeshare/frontend
npm run dev
```

Open `http://127.0.0.1:5173` in your browser.

## 2. Live Judge Walkthrough

1. **Landing Page (`/`)**:
   - Highlight the animated coordinator-to-nodes distribution diagram and the 5-stage parallel lifecycle.
2. **Sign In (`/login`)**:
   - Sign in with the demo operator credentials printed by `run_demo_cluster.py`:
     - Email: `demo@computeshare.dev`
     - Password: `ComputeShare2026!`
3. **Control Center & Network Graph (`/dashboard`, `/network`)**:
   - Show the 4 live workers streaming real `psutil` CPU and RAM telemetry over WebSockets.
   - Open **Network Graph** to show the interactive React Flow coordinator-to-worker topology.
4. **Smart Scheduler (`/scheduler`)**:
   - Show the live weighted capacity scoring table and selection rationale (`CPU + RAM + Load + Reliability`).
5. **Distributed Task Execution (`/tasks`)**:
   - Submit a **Prime Number Counting** (`1..8,000,000`) or **Matrix Multiplication** (`260x260`) task.
   - Click into the task inspector to show disjoint chunk allocation across all 4 workers, independent coordinator spot-recomputation badges (`RECOMPUTED MATCH`), and the aggregated final result.
6. **Live Fault Tolerance / Failure Recovery (`/workers` or `/network`)**:
   - Submit a heavy **Summation** (`1..20,000,000`, `power=2`, `16 chunks`) task.
   - While it runs, click **Disconnect** on one worker (or press Ctrl+C / kill one worker process).
   - Open **Activity History (`/activity`)** to show the `failure_recovery` log event and watch surviving workers finish 100% of the remaining chunks seamlessly.
7. **Single-Device vs Distributed Benchmark (`/analytics`)**:
   - Click **Run Live Benchmark** to measure actual single-core execution vs 4-worker distributed execution, verifying `EXACT MATCH` checksums alongside Speedup and Parallel Efficiency.

## 3. Connecting Another Laptop on LAN

1. Start the coordinator listening on LAN: `--host 0.0.0.0 --port 8000`
2. Open **Settings (`/settings`)** and click **Generate Enrollment Token**.
3. Copy the CLI command onto the teammate's laptop (replacing `127.0.0.1` with your LAN IP) and run `python worker/agent.py`.
