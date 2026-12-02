"""Pytest fixtures and test environment configuration."""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
WORKER_DIR = ROOT_DIR / "worker"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(WORKER_DIR) not in sys.path:
    sys.path.insert(0, str(WORKER_DIR))


@pytest.fixture()
def isolated_app(tmp_path, monkeypatch):
    """Create a fresh SQLite DB and FastAPI TestClient per test module/function."""
    db_file = tmp_path / "test_computeshare.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("HEARTBEAT_TIMEOUT_SECONDS", "4")
    monkeypatch.setenv("RECOVERY_CHECK_INTERVAL_SECONDS", "1")
    monkeypatch.setenv("VERIFICATION_SPOT_CHECK_RATE", "1.0")

    from app.core.config import get_settings
    get_settings.cache_clear()

    from app.database import session as db_session
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker

    eng = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )

    @event.listens_for(eng, "connect")
    def _set_pragmas(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    db_session.engine = eng
    db_session.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    # Refresh module-level references where SessionLocal was imported directly
    from app.api import analytics as analytics_api, ws as ws_api
    from app import main as main_mod
    analytics_api.SessionLocal = db_session.SessionLocal
    ws_api.SessionLocal = db_session.SessionLocal
    main_mod.SessionLocal = db_session.SessionLocal

    db_session.init_db()
    app = main_mod.create_app()

    with TestClient(app) as client:
        yield client, db_session.SessionLocal

    get_settings.cache_clear()
