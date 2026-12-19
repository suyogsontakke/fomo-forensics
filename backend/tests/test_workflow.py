"""Page 2: conditional retry (success and exhaustion), denial mid-run, timeout, failed-run isolation, recovery."""
from __future__ import annotations

from backend.db import connect, tx, utcnow
from backend.passports.issuer import issue, revoke
from backend.passports import PassportEnv
from backend.services import run_service


def _events(api, cid, run_id):
    return api.c.get(f"/api/cases/{cid}/events?run_id={run_id}", headers=api.h()).json()["events"]


def test_retry_succeeds(env, api):
    app, _, _ = env
    app.state.run_options = {"corrupt_attempts": 1}
    try:
        cid = api.create_case()
        run = api.investigate(cid)
    finally:
        app.state.run_options = {}
    assert run["status"] == "completed" and run["retry_count"] == 1
    evs = _events(api, cid, run["run_id"])
    types = [e["type"] for e in evs]
    assert types.count("verification.retry") == 1 and "verification.passed" in types
    assert [e["agent"] for e in evs if e["type"] == "agent.started"] == ["l", "light", "near", "l", "light", "near", "watari"]
    fail = [e for e in evs if e["type"] == "verification.check" and e["decision"] == "fail"][0]
    assert "numbers_match" in fail["outcome"]


def test_retry_exhausts_and_fails_without_report(env, api, db):
    app, _, _ = env
    app.state.run_options = {"corrupt_attempts": 9}
    try:
        cid = api.create_case()
        run = api.investigate(cid)
    finally:
        app.state.run_options = {}
    assert run["status"] == "failed" and run["error_code"] == "VERIFICATION_UNRESOLVED" and run["retry_count"] == 2
    types = [e["type"] for e in _events(api, cid, run["run_id"])]
    assert types.count("verification.retry") == 2 and types[-1] == "run.failed"
    assert db.execute("SELECT count(*) FROM reports WHERE run_id=?", (run["run_id"],)).fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM findings WHERE run_id=?", (run["run_id"],)).fetchone()[0] == 0
    r = api.c.get(f"/api/cases/{cid}/report?run_id={run['run_id']}", headers=api.h())
    assert r.status_code == 404 and r.json()["error"]["code"] == "NO_REPORT"


def test_revocation_mid_run_denies_before_execution(env, api, db):
    app, _, s = env
    penv = PassportEnv.from_settings(s)

    def hook(name):
        if name == "near":
            c = connect(s.db_path)
            revoke(c, "near")
            c.close()
    app.state.run_options = {"before_node": hook}
    try:
        cid = api.create_case()
        run = api.investigate(cid)
    finally:
        app.state.run_options = {}
        c = connect(s.db_path)
        issue(c, penv, "near")
        c.close()
    assert run["status"] == "failed" and run["error_code"] == "PASSPORT_DENIED"
    stamps = api.c.get(f"/api/cases/{cid}/runs/{run['run_id']}/passports", headers=api.h()).json()["stamps"]
    denied = [x for x in stamps if x["decision"] == "deny"]
    assert len(denied) == 1 and denied[0]["agent_id"] == "near" and denied[0]["reason_code"] == "REVOKED"
    assert stamps[-1] == denied[0]  # nothing executed after the denial
    assert db.execute("SELECT count(*) FROM reports WHERE run_id=?", (run["run_id"],)).fetchone()[0] == 0
    # A later run with a fresh passport works: the failure is isolated.
    assert api.investigate(cid)["status"] == "completed"


def test_timeout_fails_run(env, api):
    app, _, s = env
    old = s.RUN_TIMEOUT_SECONDS
    s.RUN_TIMEOUT_SECONDS = 0.0
    try:
        cid = api.create_case()
        run = api.investigate(cid)
    finally:
        s.RUN_TIMEOUT_SECONDS = old
    assert run["status"] == "failed" and run["error_code"] == "TIMEOUT"


def test_interrupted_runs_recovered_at_startup(env, api, db):
    cid = api.create_case()
    with tx(db):
        run_id = run_service.reserve(db, cid, 1, "W-H", "2026-03-14T12:00:00Z", "2026-03-14T18:00:00Z", "analyst", 1)
        db.execute("UPDATE runs SET status='running', started_at=? WHERE id=?", (utcnow(), run_id))
    assert run_service.reconcile(db) == 1
    run = api.c.get(f"/api/cases/{cid}/runs/{run_id}", headers=api.h()).json()
    assert run["status"] == "failed" and run["error_code"] == "INTERRUPTED"
    assert api.investigate(cid)["status"] == "completed"  # the case is usable again


def test_immutable_tables(api, db):
    import sqlite3
    cid = api.create_case()
    run = api.investigate(cid)
    for sql in ("UPDATE reports SET html_snapshot='x' WHERE run_id=?", "UPDATE events SET outcome='x' WHERE run_id=?",
                "UPDATE passport_stamps SET decision='deny' WHERE run_id=?", "UPDATE findings SET claim='x' WHERE run_id=?"):
        try:
            db.execute(sql, (run["run_id"],))
            raise AssertionError(f"mutation allowed: {sql}")
        except sqlite3.DatabaseError:
            pass
