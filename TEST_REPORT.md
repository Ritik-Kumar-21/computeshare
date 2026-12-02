# ComputeShare 2.0 — Functional Audit & Test Report

**Audit Date:** 2026-12-02  
**Project Directory:** `/Users/ritikchauhan/.gemini/antigravity/scratch/computeshare`  
**Coordinator LAN IP Observed:** `10.16.201.43`  
**Automated Test Command:** `.venv/bin/pytest -v tests/` (**9 passed in 20.61s**)

---

## 1. Executive Audit Summary & Root-Cause Bugs Found and Fixed

Before finalizing this report, a full code and runtime audit of the backend coordinator, worker agent, networking/CORS configuration, and concurrency paths uncovered **6 genuine bugs** that affected multi-computer LAN connectivity, worker reconnection/shutdown, and concurrent chunk completion:

| # | Area | Error Found | Root Cause | Fix Applied |
|---|---|---|---|---|
| 1 | **LAN Binding (`127.0.0.1` lock-in)** | External computers on LAN could not reach the coordinator (`:8000`) or Vite UI (`:5173`). | `HOST` defaulted to `127.0.0.1` in `config.py`, `.env.example`, and `run_demo_cluster.py`; Vite bound to `127.0.0.1` in `vite.config.js` and `package.json`. | Changed defaults to `0.0.0.0` across [config.py](backend/app/core/config.py), [.env.example](.env.example), [run_demo_cluster.py](scripts/run_demo_cluster.py), [vite.config.js](frontend/vite.config.js), and [frontend/package.json](frontend/package.json). |
| 2 | **Enrollment URL (`127.0.0.1` behind Vite proxy)** | `POST /api/auth/enrollment-token` generated `http://127.0.0.1:8000` in the worker CLI command, breaking copy-paste setup on remote laptops. | Vite proxy rewrote `Host` (`changeOrigin: true`) to `127.0.0.1:8000`. | Added `get_lan_ip()` in [config.py](backend/app/core/config.py) and updated [auth.py](backend/app/api/auth.py) to advertise `http://<LAN_IP>:8000` (e.g., `http://10.16.201.43:8000`) alongside `local_coordinator_url`. |
| 3 | **LAN CORS Restriction** | Requests from a browser on another LAN IP (`http://192.168.x.x:5173`) to `:8000` would fail CORS preflight. | `CORS_ORIGINS` only listed `localhost:5173` and `127.0.0.1:5173`. | Added `CORS_ALLOW_LAN_REGEX` (RFC1918 private subnets + `.local`) to `CORSMiddleware` in [main.py](backend/app/main.py). |
| 4 | **Root `.env` Path Resolution** | Root `.env` was ignored and SQLite DB was created in `backend/`. | `BASE_DIR` in `config.py` traversed 3 parents (`backend/`) instead of 4 (`computeshare/`). | Fixed `PROJECT_ROOT` to 4 `.parent`s in [config.py](backend/app/core/config.py). |
| 5 | **Concurrent Chunk Counter Race** | Multi-worker tasks stalled in `running` even when all chunks finished (`completed_chunks` undercounted as `1/6`). | Concurrent AnyIO threadpool workers executed `task.completed_chunks += 1` against stale SQLAlchemy session state. | Added shared `cluster_lock` ([locks.py](backend/app/core/locks.py)) across scheduler, polling, verification, heartbeat, and recovery, plus authoritative SQL count recomputation in [verifier.py](backend/app/tasks/verifier.py). |
| 6 | **Worker Graceful Shutdown & Reconnect Credentials** | `SIGINT` aborted `disconnect_gracefully()` before sending `POST /disconnect`; transient heartbeat errors unnecessarily rotated `device_secret`. | `_shutdown()` cancelled `asyncio.all_tasks(loop)` including the outer `run()` coroutine; `heartbeat_loop` called `register()` on any exception. | Added `request_shutdown()` cancelling only `_bg_tasks` and restricted `register()` re-auth to `401`/`404` responses in [agent.py](worker/agent.py); added clean `403`/`409` stale-result handling and [worker/requirements.txt](worker/requirements.txt). |

---

## 2. Automated Tests Executed (Single Host, Multi-Process & LAN Interface)

> **Scope Note:** All automated tests below ran in this workspace (`Python 3.14.7`, `pytest 9.2.0`, real `uvicorn` server, real `worker/agent.py` OS subprocesses, and live `10.16.201.43` LAN socket verification). Tests that specifically require **three separate physical machines** on a LAN are separated into Section 3.

### Test 1: LAN Binding, Multi-Worker Registration, Heartbeat, Graceful Disconnect & Reconnection
- **Test Name:** `test_audit_lan_connectivity_heartbeat_disconnect_reconnect` ([tests/test_audit_verification.py](tests/test_audit_verification.py))
- **Test Procedure:**
  1. Start `uvicorn` coordinator bound to `0.0.0.0` on a free port.
  2. Verify CORS `OPTIONS` preflight allows `http://192.168.1.77:5173` and denies `https://untrusted.example.com`.
  3. Register user, request `POST /api/auth/enrollment-token`, and confirm advertised `coordinator_url` uses the host's non-loopback LAN IP (`10.16.201.43`, never `0.0.0.0`).
  4. Spawn 3 separate `worker/agent.py` OS processes (`LAN-Node-1`, `LAN-Node-2`, `LAN-Node-3`) pointing explicitly to `http://10.16.201.43:<port>`.
  5. Verify all 3 register with distinct `device_identifier`s, transition to `idle`, and store `WorkerHeartbeat` records.
  6. Send `SIGINT` to `LAN-Node-1` and verify it transitions immediately to `offline`.
  7. Restart `LAN-Node-1` and verify it reconnects under its preserved `worker_id` and transitions back to `idle`.
- **Expected Result:** Coordinator accepts LAN-IP worker connections, enforces LAN-only CORS, tracks online/offline transitions cleanly, and preserves identity on reconnect.
- **Actual Result:** All 3 worker processes registered over `10.16.201.43`, logged heartbeats, `LAN-Node-1` transitioned to `offline` after `SIGINT`, and reconnected cleanly with identical `worker_id`.
- **Status:** **PASS**
- **Errors Found:** Initially failed prior to fixes due to `127.0.0.1` binding, `0.0.0.0`/`127.0.0.1` enrollment URL generation, and `SIGINT` cancelling `disconnect_gracefully()`.
- **Fixes Applied:** Fixes #1, #2, #3, #6 above.

### Test 2: Live Cluster & Enrollment Smoke Check over LAN IP
- **Test Name:** `curl` Live LAN Reachability Verification (`task-247` + `task-248`)
- **Test Procedure:**
  1. Launch `scripts/run_demo_cluster.py --workers 4` (`0.0.0.0:8000`) and Vite frontend (`0.0.0.0:5173`).
  2. Query `http://10.16.201.43:8000/api/health` and `http://10.16.201.43:5173/`.
  3. Login via `http://10.16.201.43:5173/api/auth/login`, call `/api/auth/enrollment-token`, and query `/api/workers`.
- **Expected Result:** HTTP 200 on both ports via LAN IP, enrollment URL points to `http://10.16.201.43:8000`, and 4 live workers report `idle`.
- **Actual Result:** `/api/health` returned `{"status":"ok","service":"ComputeShare","version":"2.0.0","heartbeat_timeout_seconds":12}`; frontend returned HTTP `200`; `ENROLL_URL: http://10.16.201.43:8000`; `LIVE_WORKERS: 4`.
- **Status:** **PASS**
- **Errors Found:** None after Fixes #1–#4.
- **Fixes Applied:** N/A (verified live after fixes).

### Test 3: Real Distributed Computation — Disjoint Chunk Splitting & Exact Aggregation
- **Test Name:** `test_audit_real_distributed_computation_disjoint_chunks` ([tests/test_audit_verification.py](tests/test_audit_verification.py))
- **Test Procedure:**
  1. Start coordinator and 3 standalone `worker/agent.py` processes (`Compute-Node-1..3`).
  2. Submit one `prime_count` task (`start=1, end=1,200,000, num_chunks=12`).
  3. Poll `GET /api/tasks/{task_id}` until `completed`.
  4. Verify `chunks` count = 12, `results` count = 12, all 12 `chunk_id`s are unique, all 3 distinct `worker_id`s processed chunks, and `final_result` matches `execute_single_device_task` (`prime_count = 92,938`, identical SHA-256 `result_checksum`).
  5. Inspect captured stdout of all 3 worker processes for `[CONNECTED]`, `[TASK_RECEIVED]`, `[TASK_COMPLETED]`, and `[RESULT_SUBMITTED]`.
- **Expected Result:** One task splits into 12 disjoint chunks distributed across all 3 workers, genuinely computed by workers, and aggregated identically to sequential execution.
- **Actual Result:** All 12 chunks completed across all 3 worker processes (`len(workers_that_computed) == 3`), `prime_count == 92938`, checksum matched `execute_single_device_task`, and worker stdout logs confirmed real execution.
- **Status:** **PASS**
- **Errors Found:** Concurrent submission race uncovered during earlier E2E run (`completed_chunks` stuck at `1/6`).
- **Fixes Applied:** Fix #5 (`cluster_lock` + authoritative SQL counts in `verifier.py`).

### Test 4: All 4 Workloads + Live Benchmarking (`test_end_to_end_three_workers_and_failover`)
- **Test Name:** `test_end_to_end_three_workers_and_failover` ([tests/test_e2e_multiworker.py](tests/test_e2e_multiworker.py))
- **Test Procedure:**
  1. Start coordinator + 3 worker processes.
  2. Execute `summation`, `prime_count`, `matrix_multiply`, and `numerical_simulation` (`monte_carlo_pi`) across the 3 workers and compare each `result_checksum` with `execute_single_device_task`.
  3. Call `POST /api/analytics/benchmark` (`prime_count` `1..1,500,000`, `9` chunks) and verify `results_match == True`, `worker_count >= 2`, `speedup > 0`, `parallel_efficiency > 0`.
  4. Hard-kill Worker 1 (`SIGKILL`) mid-task on a 12-chunk summation (`1..4,000,000`) and confirm completion + `offline` status detection.
- **Expected Result:** All 4 workload checksums match single-device execution; benchmark records real timings; crashed worker fails over cleanly.
- **Actual Result:** All 4 workloads matched single-device checksums, benchmark passed with `results_match=True`, and surviving workers completed the task after `SIGKILL`.
- **Status:** **PASS**
- **Errors Found:** Same concurrent submission counter race as Test 3 before Fix #5.
- **Fixes Applied:** Fix #5.

### Test 5: Mid-Task Failure Recovery & Duplicate Result Prevention
- **Test Name:** `test_audit_failure_recovery_mid_task_and_duplicate_prevention` ([tests/test_audit_verification.py](tests/test_audit_verification.py))
- **Test Procedure:**
  1. Start coordinator (`HEARTBEAT_TIMEOUT_SECONDS=4`, `RECOVERY_CHECK_INTERVAL_SECONDS=1`) + 3 worker processes.
  2. Submit heavy `summation` task (`1..24,000,000`, `power=2`, `12` chunks).
  3. After 0.35s (chunks active in-flight), send `SIGKILL` to `Resilient-Node-1` to simulate sudden power/network loss without graceful disconnect.
  4. Wait for missing-heartbeat monitor to mark `Resilient-Node-1` `offline` and reassign unfinished chunks to `Resilient-Node-2`/`3`.
  5. Verify task finishes `12/12` with exact mathematical result $n(n+1)(2n+1)/6 = 4608000288000004000000$.
  6. Submit a duplicate result for chunk `#0` via `POST /api/worker/tasks/{chunk_id}/result` and verify rejection (`accepted=False`, `is_duplicate=True`) and unchanged `completed_chunks == 12` and `final_result`.
- **Expected Result:** Unfinished chunks recover onto healthy peers, duplicate result is rejected without altering counts or aggregate output, and final sum is exact.
- **Actual Result:** Crashed worker marked `offline`, unfinished chunks reassigned and completed by surviving workers, exact sum matched formula, and duplicate submission returned `accepted=False, is_duplicate=True` while `completed_chunks` stayed `12`.
- **Status:** **PASS**
- **Errors Found:** `task.rejected_chunks` was not incremented immediately on duplicate detection in `verifier.py` until a later chunk synced counts.
- **Fixes Applied:** Updated [verifier.py](backend/app/tasks/verifier.py) to refresh `task.rejected_chunks` immediately upon duplicate rejection.

### Test 6: Unit & API Security/Verification Tests (`test_core_engines.py`, `test_api_lifecycle.py`)
- **Test Names:**
  - `test_auth_and_worker_api_lifecycle`
  - `test_compute_engine_matches_worker_handlers_all_workloads`
  - `test_parameter_validation_rejects_unbounded_or_arbitrary_inputs`
  - `test_weighted_scheduler_and_failure_recovery`
  - `test_result_verification_rejects_tampered_and_duplicate_submissions`
- **Test Procedure:** Verify JWT registration/login/401 protection, device secret validation, rejection of arbitrary `code` parameters and oversized bounds, weighted scoring preference for high-core/low-CPU workers, tampered result rejection via coordinator recomputation, and duplicate submission rejection.
- **Expected Result:** All 5 unit/API tests pass.
- **Actual Result:** All 5 passed cleanly (`5/5`).
- **Status:** **PASS**
- **Errors Found:** None.
- **Fixes Applied:** None needed.

---

## 3. Manual Tests Requiring Three Separate Physical Computers

> **Honest Verification Boundary:** This development machine has only one physical OS host, so cross-machine Wi-Fi/router routing, macOS/Windows/Linux host firewalls, and separate physical hardware telemetry **could not be physically executed across three separate laptops in this environment**. Those physical multi-laptop tests are marked **PENDING PHYSICAL HARDWARE** below with exact verification steps.

### Physical Test A: Three Separate Physical Computers on Shared LAN / Wi-Fi
- **Test Name:** `physical_three_machine_lan_cluster`
- **Status:** **NOT RUN — REQUIRES 3 PHYSICAL COMPUTERS**
- **Procedure to Execute on 3 Laptops:**
  1. **Computer 1 (Coordinator Host — e.g. `10.16.201.43`)**:
     ```bash
     cd computeshare
     .venv/bin/python scripts/run_demo_cluster.py --workers 1 --host 0.0.0.0 --port 8000
     # In another terminal:
     cd computeshare/frontend && npm run dev
     ```
     Open `http://10.16.201.43:5173`, sign in, go to **Settings**, and click **Generate Enrollment Token**. Verify the displayed CLI command uses `http://10.16.201.43:8000`.
  2. **Ensure OS Firewall Allows Ports `8000` and `5173`** on Computer 1 (macOS Application Firewall / Windows Defender Firewall / `ufw`).
  3. **Computer 2 & Computer 3 (Remote Worker Laptops)**:
     Copy the `worker/` folder and install [worker/requirements.txt](worker/requirements.txt):
     ```bash
     python3 -m venv .venv && source .venv/bin/activate
     pip install -r worker/requirements.txt
     python worker/agent.py --coordinator http://10.16.201.43:8000 --token <TOKEN> --name Laptop-02
     ```
     (Repeat on Computer 3 with `--name Laptop-03`).
- **Expected Result:**
  - All 3 laptops appear in **Worker Nodes** and **Network Graph** with distinct hostnames, OS details, real CPU cores, and live `psutil` RAM/CPU telemetry.
  - Submitting a 12-chunk task distributes chunks across all 3 physical laptops (`[TASK_RECEIVED]` visible in all 3 terminals).
  - Unplugging Wi-Fi or killing `agent.py` on Computer 2 causes Computer 1's coordinator to mark `Laptop-02` `offline` within `HEARTBEAT_TIMEOUT_SECONDS` (12s) and reassign unfinished chunks to Computer 1 and Computer 3.
  - Re-enabling Wi-Fi on Computer 2 brings `Laptop-02` back `online` automatically without restarting the coordinator.

---

## 4. Final Automated Verification Ledger

| Suite File | Tests | Result | Duration |
|---|---|---|---|
| [tests/test_api_lifecycle.py](tests/test_api_lifecycle.py) | 1 | **PASS** | — |
| [tests/test_audit_verification.py](tests/test_audit_verification.py) | 3 | **PASS** | — |
| [tests/test_core_engines.py](tests/test_core_engines.py) | 4 | **PASS** | — |
| [tests/test_e2e_multiworker.py](tests/test_e2e_multiworker.py) | 1 | **PASS** | — |
| **Total Automated Suite** | **9** | **9 PASSED** | **20.61s** |
| Frontend Build (`cd frontend && npm run build`) | 1 | **PASS** | **1.37s** |
