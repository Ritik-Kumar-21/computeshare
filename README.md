# ComputeShare 2.0

> **"Your Idle Computing Power. A Collective Supercomputer."**

ComputeShare 2.0 is a full-stack distributed computing platform built for **CodeBuild 2.0 at Delhi Technological University**. It coordinates multiple authorized computers to partition bounded computational tasks into independent chunks, score and balance execution across heterogeneous nodes, verify results via independent spot recomputation, recover automatically from worker failures, and measure genuine distributed speedup.

## Key Capabilities

- **Genuine Distributed Execution**: Supports 4 bounded, deterministic workloads (`summation`, `prime_count`, `matrix_multiply`, `numerical_simulation`) partitioned across standalone Python worker processes.
- **Weighted Smart Scheduler**: Evaluates worker eligibility and ranks nodes using transparent weighted scoring across CPU headroom, available RAM, current active chunk load, and historical reliability.
- **Independent Result Verification**: Validates schemas and numeric bounds, detects duplicate submissions, and independently recomputes spot-checked chunks on the coordinator to reject tampered outputs.
- **Automatic Failure Recovery**: Heartbeat timeout monitoring detects crashed or disconnected workers, marks them offline, and immediately re-queues unfinished chunks to healthy peers.
- **Live Telemetry & Network Visualisation**: Real-time WebSocket updates (`/ws/dashboard`, `/ws/workers`, `/ws/tasks`), interactive React Flow cluster graph, Recharts resource monitors, and single-device vs distributed benchmarking.
- **Security First**: `bcrypt` password hashing, signed JWT authentication, device-specific `X-Worker-Secret` credentials, sliding-window rate limiting, and zero arbitrary code or shell execution.

## Project Structure

```text
computeshare/
├── backend/
│   ├── app/
│   │   ├── api/            # Auth, Workers, Tasks, Worker Execution, Analytics, WebSockets
│   │   ├── core/           # Settings, JWT/bcrypt security, rate limiter, state locks
│   │   ├── database/       # SQLite (WAL mode) + SQLAlchemy engine & init
│   │   ├── models/         # 9 ORM models (Users, Workers, Tasks, Chunks, Results, Benchmarks, Logs)
│   │   ├── scheduler/      # Weighted eligibility & capacity scoring scheduler
│   │   ├── schemas/        # Strict Pydantic v2 request/response validation
│   │   ├── services/       # WebSocket manager & activity event logger
│   │   ├── tasks/          # Bounded compute engine & independent verification engine
│   │   ├── workers/        # Heartbeat timeout monitor & failure recovery engine
│   │   └── main.py         # FastAPI app & lifespan background monitor
│   └── requirements.txt
├── worker/
│   ├── agent.py            # Standalone async worker agent (HTTPX + WebSockets + reconnect)
│   ├── config.py           # Worker configuration & deterministic device IDs
│   ├── monitor.py          # Real hardware & OS telemetry via psutil
│   └── task_handlers.py    # Bounded standalone computational handlers
├── frontend/
│   └── src/
│       ├── components/     # MetricCard, StatusBadge, HeroNetworkVisual
│       ├── hooks/          # AuthProvider (JWT) & WebSocket live hook
│       ├── layouts/        # Responsive control-plane sidebar & header
│       ├── pages/          # All 12 pages (Landing, Auth, Dashboard, Workers, Tasks, Resources, Network, Scheduler, Analytics, Activity, Settings)
│       └── services/       # REST API client
├── scripts/
│   └── run_demo_cluster.py # One-command launcher for coordinator + N local worker agents
├── tests/                  # Unit, API lifecycle, and 3-worker live process E2E tests
├── docs/
│   ├── ARCHITECTURE.md
│   └── HACKATHON_DEMO.md
└── .env.example
```

## Quick Setup & Run

### 1. Backend & Worker Virtual Environment

```bash
cd computeshare
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
```

### 2. Frontend Dependencies

```bash
cd frontend
npm install
```

### 3. Run the Full Cluster (Coordinator + 4 Workers + Frontend)

Terminal 1 (starts FastAPI coordinator + 4 standalone worker agents):
```bash
cd computeshare
.venv/bin/python scripts/run_demo_cluster.py --workers 4
```

Terminal 2 (starts Vite React frontend):
```bash
cd computeshare/frontend
npm run dev
```

Visit `http://127.0.0.1:5173`.

### 4. Manual Coordinator + Individual Worker Startup

Start Coordinator:
```bash
cd computeshare
PYTHONPATH=backend .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Attach a worker using an enrollment token from **Settings** or **Worker Nodes**:
```bash
.venv/bin/python worker/agent.py --coordinator http://127.0.0.1:8000 --token <ENROLLMENT_TOKEN> --name MyLaptop-01
```

## Automated Testing

Run the full Pytest suite (unit tests, security/validation tests, verification tests, failure recovery, and a live 3-worker subprocess E2E cluster test):

```bash
cd computeshare
.venv/bin/pytest -v tests/
```

## Documentation

- [Architecture Diagram & Lifecycle](docs/ARCHITECTURE.md)
- [Hackathon Judge Demo Script](docs/HACKATHON_DEMO.md)
