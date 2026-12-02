# ComputeShare 2.0 — System Architecture

## High-Level Topology

```
                       +-----------------------------------+
                       |     React 18 + Vite Frontend      |
                       |  Control Center • React Flow Map  |
                       |  Recharts Telemetry • Benchmarks  |
                       +-----------------+-----------------+
                                         | HTTP REST + WebSockets (/ws/*)
                                         v
+---------------------------------------------------------------------------------+
|                      FastAPI Coordinator Control Plane                          |
|                                                                                 |
|  +---------------+   +--------------------+   +------------------------------+  |
|  | JWT & Worker  |   | Weighted Scheduler |   |   Verification & Aggregator  |  |
|  | Auth Guard    |-->| (CPU/RAM/Load/Rel) |-->| Spot Recomputation + Digest  |  |
|  +---------------+   +--------------------+   +------------------------------+  |
|                                |                              |                 |
|  +-----------------------------v------------------------------v--------------+  |
|  |               SQLite (WAL Mode) via SQLAlchemy 2.0 ORM                    |  |
|  |  Users • WorkerNodes • Tasks • Chunks • Assignments • Results • Logs      |  |
|  +---------------------------------------------------------------------------+  |
|                                ^                                                |
|  +-----------------------------+---------------------------------------------+  |
|  |           Background Heartbeat & Failure Recovery Monitor                 |  |
|  |    Detects missed heartbeats -> marks offline -> requeues & reassigns     |  |
|  +---------------------------------------------------------------------------+  |
+--------+-----------------------------+-----------------------------+------------+
         | HTTPS / WS                  | HTTPS / WS                  | HTTPS / WS
         v                             v                             v
+------------------+          +------------------+          +------------------+
| Worker Agent #1  |          | Worker Agent #2  |          | Worker Agent #N  |
| psutil Telemetry |          | psutil Telemetry |          | psutil Telemetry |
| Bounded Handlers |          | Bounded Handlers |          | Bounded Handlers |
+------------------+          +------------------+          +------------------+
```

## Distributed Execution Pipeline

1. **Task Validation & Partitioning (`compute_engine.py`)**:
   - Strict Pydantic schema validation rejects oversized bounds and forbidden keys (`code`, `shell`, `exec`).
   - Tasks are partitioned into disjoint chunks (`summation` sub-ranges, `prime_count` intervals, `matrix_multiply` row blocks, or `numerical_simulation` seeded batches).
2. **Weighted Scheduling (`scheduler.py`)**:
   - Filters workers for online status, fresh heartbeat, free memory, CPU headroom below 95%, and reliability threshold.
   - Scores each eligible worker transparently:
     `Score = w_cpu * CPU_Capacity + w_mem * Memory_Share + w_load * Load_Headroom + w_rel * Reliability`
   - Records structured `score_breakdown_json` and human-readable `selection_reason` in `TaskAssignment`.
3. **Worker Execution (`worker/agent.py`)**:
   - Standalone Python process using `psutil` for real hardware metrics and `httpx` + `websockets` for low-latency task pickup.
   - Executes only predefined handlers in `worker/task_handlers.py`.
4. **Result Verification (`verifier.py`)**:
   - Checks task/chunk match, worker authorization, duplicate submission prevention, and numeric invariants.
   - Independently recomputes selected chunks (chunk 0 + spot-check sample + low-reliability retries) on the coordinator.
   - Rejects mismatched results, drops worker reliability, and re-queues the chunk for a healthy peer.
5. **Failure Recovery (`recovery.py`)**:
   - Background monitor scans `last_heartbeat_at` every `RECOVERY_CHECK_INTERVAL_SECONDS`.
   - When a node exceeds `HEARTBEAT_TIMEOUT_SECONDS` (or explicitly disconnects), unfinished `assigned`/`running` chunks are returned to `pending` and immediately dispatched to surviving workers.
