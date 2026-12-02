"""API integration tests covering auth, worker lifecycle, task execution, and security."""


def test_auth_and_worker_api_lifecycle(isolated_app):
    client, _SessionLocal = isolated_app

    # 1. Protected routes require auth
    unauth = client.get("/api/workers")
    assert unauth.status_code == 401

    # 2. Register user
    reg = client.post(
        "/api/auth/register",
        json={
            "full_name": "DTU Operator",
            "email": "operator@dtu.ac.in",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    token = reg.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/register",
        json={"full_name": "Dup", "email": "operator@dtu.ac.in", "password": "StrongPassword123!"},
    )
    assert dup.status_code == 409

    # Login works
    login = client.post(
        "/api/auth/login",
        json={"email": "operator@dtu.ac.in", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200

    # /me works
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "operator@dtu.ac.in"

    # Issue enrollment token
    enroll = client.post("/api/auth/enrollment-token", headers=headers)
    assert enroll.status_code == 200
    enroll_token = enroll.json()["enrollment_token"]

    # Register worker using enrollment token
    w_reg = client.post(
        "/api/workers/register",
        headers={"Authorization": f"Bearer {enroll_token}"},
        json={
            "device_identifier": "test-laptop-01",
            "device_name": "Laptop-01",
            "os_name": "Darwin",
            "cpu_cores": 8,
            "total_memory_mb": 16384,
            "available_memory_mb": 10000,
            "cpu_utilization": 12.5,
            "memory_utilization": 39.0,
            "max_concurrent_chunks": 2,
        },
    )
    assert w_reg.status_code == 201
    w_data = w_reg.json()
    w_id = w_data["worker_id"]
    w_headers = {
        "X-Worker-Id": w_id,
        "X-Worker-Secret": w_data["device_secret"],
    }

    # Heartbeat with valid device credentials
    hb = client.post(
        f"/api/workers/{w_id}/heartbeat",
        headers=w_headers,
        json={
            "cpu_utilization": 22.0,
            "available_memory_mb": 9800,
            "memory_utilization": 40.0,
            "active_chunks_count": 0,
            "status": "idle",
            "latency_ms": 2.4,
        },
    )
    assert hb.status_code == 200

    # Heartbeat with bad secret rejected
    bad_hb = client.post(
        f"/api/workers/{w_id}/heartbeat",
        headers={"X-Worker-Id": w_id, "X-Worker-Secret": "invalid"},
        json={"cpu_utilization": 10, "available_memory_mb": 5000, "memory_utilization": 50},
    )
    assert bad_hb.status_code == 401

    # Reject forbidden arbitrary code task payload
    bad_task = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "task_type": "summation",
            "parameters": {"code": "import os; os.system('id')", "start": 1, "end": 100},
        },
    )
    assert bad_task.status_code == 422

    # Create valid summation task -> worker polls & finishes it
    task_resp = client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "API Sum Test",
            "task_type": "summation",
            "parameters": {"start": 1, "end": 1000, "power": 2},
            "num_chunks": 2,
        },
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    poll = client.get("/api/worker/tasks", headers=w_headers)
    assert poll.status_code == 200
    chunks = poll.json()["chunks"]
    assert len(chunks) == 2

    from task_handlers import execute_authorized_chunk
    for ch in chunks:
        out = execute_authorized_chunk(ch["task_type"], ch["payload"])
        sub = client.post(
            f"/api/worker/tasks/{ch['chunk_id']}/result",
            headers=w_headers,
            json={"task_id": task_id, "result": out, "execution_time_ms": 4.2, "status": "completed"},
        )
        assert sub.status_code == 200
        assert sub.json()["verification_status"] == "verified"

    detail = client.get(f"/api/tasks/{task_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["task"]["status"] == "completed"
    # sum_{i=1}^{1000} i^2 = 1000*1001*2001/6 = 333833500
    assert detail.json()["task"]["final_result"]["exact_sum_str"] == "333833500"

    # Disconnect worker cleanly
    disc = client.post(f"/api/workers/{w_id}/disconnect", headers=headers)
    assert disc.status_code == 200
    assert disc.json()["status"] == "offline"
