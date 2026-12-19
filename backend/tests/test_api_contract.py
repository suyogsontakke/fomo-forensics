"""Page 4: the actual OpenAPI method/path set equals the 25 operations, health exception included."""
from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import create_app

from .conftest import make_settings

EXPECTED = {
    ("POST", "/api/auth/register"), ("POST", "/api/auth/login"), ("GET", "/api/auth/me"), ("POST", "/api/auth/logout"),
    ("GET", "/health"), ("GET", "/api/cases"), ("POST", "/api/cases"), ("GET", "/api/cases/{case_id}/graph"),
    ("GET", "/api/cases/{case_id}/records"), ("POST", "/api/cases/{case_id}/investigate"),
    ("GET", "/api/cases/{case_id}/runs"), ("GET", "/api/cases/{case_id}/runs/{run_id}"),
    ("GET", "/api/cases/{case_id}/findings"), ("POST", "/api/cases/{case_id}/evidence"),
    ("POST", "/api/cases/{case_id}/review"), ("GET", "/api/cases/{case_id}/report"),
    ("GET", "/api/cases/{case_id}/events"), ("POST", "/api/evaluations/standard"),
    ("GET", "/api/evaluations/{evaluation_id}"), ("POST", "/api/benchmarks"), ("GET", "/api/benchmarks/{benchmark_id}"),
    ("GET", "/api/agents"), ("GET", "/api/agents/{agent_id}/passport"), ("POST", "/api/agents/passports/verify"),
    ("GET", "/api/cases/{case_id}/runs/{run_id}/passports"),
}
PUBLIC = {("POST", "/api/auth/register"), ("POST", "/api/auth/login"), ("GET", "/health")}


def test_openapi_has_exactly_25_operations(env):
    _, client, _ = env
    spec = client.get("/openapi.json").json()
    actual = {(m.upper(), p) for p, ops in spec["paths"].items() for m in ops}
    assert len(EXPECTED) == 25
    assert actual == EXPECTED


def test_protected_operations_require_auth(env):
    _, client, _ = env
    for method, path in EXPECTED - PUBLIC:
        url = path.replace("{case_id}", "1").replace("{run_id}", "run_000000000000").replace(
            "{evaluation_id}", "x").replace("{benchmark_id}", "x").replace("{agent_id}", "l")
        r = client.request(method, url, json={})
        assert r.status_code == 401, (method, path, r.status_code)
        assert r.json()["error"]["code"] == "AUTH_REQUIRED"


def test_error_contract_and_request_id(env):
    _, client, _ = env
    r = client.get("/api/nope", headers={"X-Request-ID": "req-abc-123"})
    assert r.status_code == 404
    body = r.json()
    assert set(body) == {"error", "request_id"} and set(body["error"]) == {"code", "message", "details"}
    assert body["request_id"] == "req-abc-123" == r.headers["X-Request-ID"]
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_validation_and_payload_limits(env):
    _, client, _ = env
    r = client.post("/api/auth/login", json={"username": "a"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
    r = client.post("/api/auth/login", content=b"x" * 70000, headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and r.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_health_ok_and_503(env, tmp_path):
    _, client, _ = env
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert set(r.json()["checks"]) == {"database", "registry", "engine"}
    # A fresh instance without passports is unhealthy (registry check), not silently OK.
    s = make_settings(tmp_path / "other")
    with TestClient(create_app(s)) as c2:
        r2 = c2.get("/health")
        assert r2.status_code == 503 and r2.json()["checks"]["registry"]["ok"] is False


def test_refuses_to_start_with_placeholder_secrets(tmp_path):
    s = make_settings(tmp_path, JWT_SECRET="<random-secret>")
    try:
        with TestClient(create_app(s)):
            raise AssertionError("should not start")
    except RuntimeError as e:
        assert "JWT_SECRET" in str(e)


def test_docs_can_be_disabled(tmp_path):
    s = make_settings(tmp_path, ENABLE_DOCS=False)
    with TestClient(create_app(s)) as c:
        assert c.get("/docs").status_code == 404
        assert c.get("/openapi.json").status_code == 404
