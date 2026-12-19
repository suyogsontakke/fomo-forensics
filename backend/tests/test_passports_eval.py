"""Passport endpoints, CLI, evaluation suite (including that it can fail), benchmark and its global lock."""
from __future__ import annotations

import json

from backend.db import connect, tx, utcnow
from backend.passports import PassportEnv
from backend.passports.__main__ import main as cli
from backend.passports.issuer import rotate


def test_agents_and_passports(api):
    agents = api.c.get("/api/agents", headers=api.h()).json()
    assert [a["passport_id"] for a in agents] == ["KT-L-001", "KT-LIGHT-002", "KT-NEAR-003", "KT-WATARI-004"]
    assert agents[0]["capabilities"] == ["graph.read", "records.read", "candidates.write"]
    p = api.c.get("/api/agents/near/passport", headers=api.h()).json()
    assert p["claims"]["capabilities"] == ["records.read", "candidates.read", "alternatives.read", "findings.verify", "retry.request"]
    assert set(p["claims"]) >= {"iss", "aud", "sub", "passport_id", "revision", "jti", "role", "team", "capabilities", "mode",
                                "policy_version", "engine_revision", "iat", "exp"}
    assert "PRIVATE" not in json.dumps(p)
    v = api.c.post("/api/agents/passports/verify", json={"signed_jws": p["signed_jws"]}, headers=api.h()).json()
    assert v["signature_valid"] and v["authorized"] and v["reason_code"] == "ACTIVE"
    assert api.c.get("/api/agents/kira/passport", headers=api.h()).status_code == 404


def test_signature_vs_eligibility_after_rotation(env, api):
    _, _, s = env
    old = api.c.get("/api/agents/l/passport", headers=api.h()).json()["signed_jws"]
    c = connect(s.db_path)
    rotate(c, PassportEnv.from_settings(s), "l", new_key=True)
    c.close()
    v = api.c.post("/api/agents/passports/verify", json={"signed_jws": old}, headers=api.h()).json()
    assert v["signature_valid"] is True and v["authorized"] is False and v["reason_code"] == "STALE_REVISION"
    tampered = old[:-4] + ("AAAA" if not old.endswith("AAAA") else "BBBB")
    t = api.c.post("/api/agents/passports/verify", json={"signed_jws": tampered}, headers=api.h()).json()
    assert t["signature_valid"] is False and t["authorized"] is False


def test_no_issue_or_revoke_route_exists(env):
    _, client, _ = env
    paths = client.get("/openapi.json").json()["paths"]
    assert not [p for p in paths if any(w in p for w in ("issue", "revoke", "rotate"))]


def test_cli_init_list_rotate_revoke(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "cli.db"))
    monkeypatch.setenv("PASSPORT_KEY_DIR", str(tmp_path / "keys"))
    from backend.config import get_settings
    get_settings.cache_clear()
    try:
        assert cli(["init"]) == 0 and cli(["init"]) == 0
        assert cli(["rotate", "light"]) == 0 and cli(["revoke", "watari"]) == 0 and cli(["list"]) == 0
        out = capsys.readouterr().out
        assert "KT-LIGHT-002   rev 2   active" in out and "KT-WATARI-004  rev 1   revoked" in out
        assert "All four passports already active." in out
    finally:
        get_settings.cache_clear()


def test_evaluation_suite_via_api(api):
    r = api.c.post("/api/evaluations/standard", json={"suite": "cyber01_v2", "seed": 42}, headers=api.h(key=True))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "completed" and body["total"] == 12
    failed = [c for c in body["results"]["checks"] if not c["passed"]]
    assert body["passed"] == 12, failed
    assert all({"expected", "actual", "evidence"} <= set(c) for c in body["results"]["checks"])
    again = api.c.get(f"/api/evaluations/{body['evaluation_id']}", headers=api.h()).json()
    assert again["passed"] == body["passed"]


def test_evaluation_detects_a_broken_engine(monkeypatch, env):
    """If verification were bypassed and claims fabricated, C01 must fail: passes are not hardcoded."""
    from backend.agents import l as l_agent
    from backend.services.evaluation import c01_citations
    from backend.services.workspace import Workspace
    real = l_agent.claim_text
    monkeypatch.setattr(l_agent, "claim_text", lambda f: real(f).replace("TXU", "TXU (approx)"))
    _, _, s = env
    ws = Workspace(PassportEnv.from_settings(s))
    try:
        result = c01_citations(ws, 42)
    finally:
        ws.close()
    assert result["passed"] is False


def test_benchmark_via_api_and_global_lock(api, db):
    r = api.c.post("/api/benchmarks", json={"suite": "cyber01_v2", "seeds": [42], "repetitions": 1}, headers=api.h(key=True))
    assert r.status_code == 200, r.text
    res = r.json()["results"]
    m = res["metrics"]
    assert m["full"]["trials"] == m["baseline"]["trials"] == 1
    assert m["full"]["revision_pass_rate"] == {"num": 1, "den": 1}
    assert m["baseline"]["revision_pass_rate"] == {"num": 0, "den": 1}
    assert m["full"]["alternatives_coverage"]["num"] == m["full"]["alternatives_coverage"]["den"] > 0
    assert m["baseline"]["alternatives_coverage"]["num"] == 0
    obs = res["observations"]
    assert sum(o["gate_checks"] for o in obs if o["mode"] == "full") == m["full"]["gate_checks"] > 0
    user = db.execute("SELECT id FROM users LIMIT 1").fetchone()[0]
    with tx(db):
        db.execute("INSERT INTO benchmarks(id, owner_id, suite, seeds_json, repetitions, status, created_at) "
                   "VALUES ('bench_lock', ?, 'cyber01_v2', '[42]', 1, 'running', ?)", (user, utcnow()))
    busy = api.c.post("/api/benchmarks", json={"suite": "cyber01_v2", "seeds": [43], "repetitions": 1}, headers=api.h(key=True))
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "BENCHMARK_RUNNING"
    bad = api.c.post("/api/benchmarks", json={"suite": "cyber01_v2", "seeds": [1, 2, 3, 4], "repetitions": 1},
                     headers=api.h(key=True))
    assert bad.status_code == 422
