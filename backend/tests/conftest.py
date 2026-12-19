from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.db import connect, migrate
from backend.main import create_app
from backend.passports import PassportEnv
from backend.passports.issuer import init as init_passports

INVITE = "test-invite-code-123"
PASSWORD = "correct horse battery"
HUB = {"wallet": "W-H", "start_utc": "2026-03-14T12:00:00Z", "end_utc": "2026-03-14T18:00:00Z"}


def make_settings(tmp: Path, **over) -> Settings:
    base = dict(DB_PATH=str(tmp / "test.db"), JWT_SECRET="x" * 48, INVITE_CODE=INVITE,
                PASSPORT_KEY_DIR=str(tmp / "keys"), CORS_ORIGINS="http://localhost:5173", RUN_TIMEOUT_SECONDS=30)
    base.update(over)
    return Settings(_env_file=None, **base)


class Api:
    def __init__(self, client: TestClient, settings: Settings):
        self.c, self.settings = client, settings
        self.token = ""

    def h(self, key: bool = False, **extra) -> dict:
        h = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        if key:
            h["Idempotency-Key"] = str(uuid.uuid4())
        return h | extra

    def signup(self, username: str) -> "Api":
        r = self.c.post("/api/auth/register", json={"username": username, "password": PASSWORD, "invite_code": INVITE})
        assert r.status_code == 201, r.text
        r = self.c.post("/api/auth/login", json={"username": username, "password": PASSWORD})
        assert r.status_code == 200, r.text
        self.token = r.json()["access_token"]
        return self

    def create_case(self, scenario: str = "shared_payment_hub", seed: int = 42) -> int:
        r = self.c.post("/api/cases", json={"scenario": scenario, "seed": seed}, headers=self.h(key=True))
        assert r.status_code == 201, r.text
        return r.json()["case_id"]

    def investigate(self, case_id: int, version: int = 1, scope: dict | None = None) -> dict:
        r = self.c.post(f"/api/cases/{case_id}/investigate", json={**(scope or HUB), "expected_version": version},
                        headers=self.h(key=True))
        assert r.status_code == 200, r.text
        return self.wait(case_id, r.json()["run_id"])

    def wait(self, case_id: int, run_id: str, timeout: float = 30) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            r = self.c.get(f"/api/cases/{case_id}/runs/{run_id}", headers=self.h())
            assert r.status_code == 200, r.text
            if r.json()["status"] in ("completed", "failed"):
                return r.json()
            time.sleep(0.05)
        raise AssertionError("run did not finish")


@pytest.fixture
def env(tmp_path):
    settings = make_settings(tmp_path)
    conn = connect(settings.db_path)
    migrate(conn)
    init_passports(conn, PassportEnv.from_settings(settings))
    conn.close()
    app = create_app(settings)
    with TestClient(app) as client:
        app.state.auth_rate_limit = 1000
        yield app, client, settings


@pytest.fixture
def api(env):
    app, client, settings = env
    return Api(client, settings).signup("analyst1")


@pytest.fixture
def db(env):
    conn = connect(env[2].db_path)
    yield conn
    conn.close()
