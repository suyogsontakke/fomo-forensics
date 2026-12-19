"""The defining demo end to end through the real API: W-H, T01-T04, R05 revision, stale review, history."""
from __future__ import annotations

import threading
import uuid

from .conftest import HUB, Api


def test_shared_hub_r05_acceptance_path(api, db):
    cid = api.create_case()
    # v1 graph and records: all four transfers inspectable, R05 invisible everywhere.
    g = api.c.get(f"/api/cases/{cid}/graph?version=1", headers=api.h()).json()
    assert {"T01", "T02", "T03", "T04"} <= {e["id"] for e in g["edges"]} and "R05" not in str(g)
    recs = api.c.get(f"/api/cases/{cid}/records?version=1&ids=T01&ids=T02&ids=T03&ids=T04&ids=R05", headers=api.h()).json()
    assert [r["record_id"] for r in recs["records"]] == ["T01", "T02", "T03", "T04"] and recs["missing_ids"] == ["R05"]
    t01 = recs["records"][0]
    assert (t01["from_wallet"], t01["to_wallet"], t01["amount_minor"], t01["unit"], t01["timestamp_utc"]) == \
           ("W-A", "W-H", 10000, "TXU", "2026-03-14T13:00:00Z")

    run1 = api.investigate(cid)
    assert run1["status"] == "completed" and run1["dataset_version"] == 1
    f1 = api.c.get(f"/api/cases/{cid}/findings?run_id={run1['run_id']}", headers=api.h()).json()["findings"]
    assert len(f1) == 1
    f = f1[0]
    assert f["record_ids"] == ["T01", "T02", "T03", "T04"] and f["status"] == "supported_observation"
    assert "300 TXU" in f["claim"] and "250 TXU" in f["claim"]
    assert f["alternatives"][0]["claim"] == "Routine payment processing" and f["alternatives"][0]["status"] == "untested"
    assert any("T04" in u and "unknown" in u for u in f["uncertainty"])
    assert {p["agent"] for p in f["provenance"]} == {"l", "light", "near", "watari"}
    for word in ("same funds moved", "common control"):
        assert any(word in u for u in f["uncertainty"])  # stated as NOT shown, never asserted

    events = api.c.get(f"/api/cases/{cid}/events?run_id={run1['run_id']}&after_seq=0", headers=api.h()).json()
    seqs = [e["seq"] for e in events["events"]]
    assert seqs == sorted(seqs) == list(range(1, len(seqs) + 1))
    started = [e["agent"] for e in events["events"] if e["type"] == "agent.started"]
    assert started == ["l", "light", "near", "watari"]
    later = api.c.get(f"/api/cases/{cid}/events?run_id={run1['run_id']}&after_seq={seqs[-3]}", headers=api.h()).json()
    assert [e["seq"] for e in later["events"]] == seqs[-2:]

    rep1 = api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}&format=json", headers=api.h())
    html1 = api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}&format=html", headers=api.h())
    assert rep1.status_code == 200 and "R05" not in rep1.text and "R05" not in html1.text
    assert html1.headers["content-type"].startswith("text/html") and "default-src 'none'" in html1.headers["content-security-policy"]

    # Release R05 against v1: new version, distinct run, same scope.
    ev = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "R05", "expected_version": 1}, headers=api.h(key=True))
    assert ev.status_code == 200, ev.text
    evb = ev.json()
    assert evb["dataset_version"] == 2 and evb["duplicate"] is False and evb["run_id"] != run1["run_id"]
    run2 = api.wait(cid, evb["run_id"])
    assert run2["status"] == "completed" and run2["scope"] == run1["scope"]
    f2 = api.c.get(f"/api/cases/{cid}/findings?run_id={run2['run_id']}", headers=api.h()).json()["findings"][0]
    alt = f2["alternatives"][0]
    assert alt["status"] == "plausible" and alt["record_ids"] == ["R05"]
    assert f2["record_ids"] == ["T01", "T02", "T03", "T04"] and f2["status"] == "supported_observation"
    assert any("T04" in u and "unknown" in u for u in f2["uncertainty"])  # purpose stays unresolved

    # Old report preserved byte-for-byte; old stamps preserved.
    rep1b = api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}&format=json", headers=api.h())
    assert rep1b.content == rep1.content and rep1b.headers["X-Report-SHA256"] == rep1.headers["X-Report-SHA256"]
    p1 = api.c.get(f"/api/cases/{cid}/runs/{run1['run_id']}/passports", headers=api.h()).json()
    assert len(p1["passports"]) == 4 and p1["stamps"] and all(s["decision"] == "allow" for s in p1["stamps"])

    # Stale review rejected without changing snapshots; current run accepted.
    stale = api.c.post(f"/api/cases/{cid}/review", json={"run_id": run1["run_id"], "decision": "accept", "note": "x"},
                       headers=api.h(key=True))
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_REVIEW"
    ok = api.c.post(f"/api/cases/{cid}/review", json={"run_id": run2["run_id"], "decision": "accept", "note": "R05 noted"},
                    headers=api.h(key=True))
    assert ok.status_code == 200 and ok.json()["decision"] == "accept"
    assert api.c.get(f"/api/cases/{cid}/report?run_id={run1['run_id']}", headers=api.h()).content == rep1.content
    detail = api.c.get(f"/api/cases/{cid}/runs/{run2['run_id']}", headers=api.h()).json()
    assert detail["reviews"][0]["decision"] == "accept" and detail["reviewable"] is True
    assert api.c.get(f"/api/cases/{cid}/runs/{run1['run_id']}", headers=api.h()).json()["reviewable"] is False

    # Releasing R05 again never creates a third version or another run.
    again = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "R05", "expected_version": 2}, headers=api.h(key=True))
    assert again.json()["duplicate"] is True and again.json()["run_id"] == run2["run_id"]
    assert db.execute("SELECT current_version FROM cases WHERE id=?", (cid,)).fetchone()[0] == 2
    assert db.execute("SELECT count(*) FROM runs WHERE case_id=?", (cid,)).fetchone()[0] == 2


def test_other_owner_sees_nothing(env, api):
    _, client, s = env
    cid = api.create_case()
    run = api.investigate(cid)
    other = Api(client, s).signup("intruder")
    for path in (f"/api/cases/{cid}/graph", f"/api/cases/{cid}/records", f"/api/cases/{cid}/runs",
                 f"/api/cases/{cid}/runs/{run['run_id']}", f"/api/cases/{cid}/findings", f"/api/cases/{cid}/report",
                 f"/api/cases/{cid}/events", f"/api/cases/{cid}/runs/{run['run_id']}/passports"):
        r = other.c.get(path, headers=other.h())
        assert r.status_code == 404, path
    r = other.c.post(f"/api/cases/{cid}/review", json={"run_id": run["run_id"], "decision": "accept", "note": ""},
                     headers=other.h(key=True))
    assert r.status_code == 404
    assert other.c.get("/api/cases", headers=other.h()).json() == []


def test_stale_version_and_scope_validation(api):
    cid = api.create_case()
    bad = api.c.post(f"/api/cases/{cid}/investigate", json={**HUB, "expected_version": 2}, headers=api.h(key=True))
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "STALE_VERSION"
    wide = api.c.post(f"/api/cases/{cid}/investigate", json={"wallet": "W-H", "start_utc": "2026-03-10T00:00:00Z",
                                                            "end_utc": "2026-03-17T00:00:01Z", "expected_version": 1},
                      headers=api.h(key=True))
    assert wide.status_code == 422 and wide.json()["error"]["code"] == "INVALID_WINDOW"
    unknown = api.c.post(f"/api/cases/{cid}/investigate", json={**HUB, "wallet": "W-QQ", "expected_version": 1},
                         headers=api.h(key=True))
    assert unknown.status_code == 422
    early = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "R05", "expected_version": 1}, headers=api.h(key=True))
    assert early.status_code == 409 and early.json()["error"]["code"] == "NO_COMPLETED_RUN"
    nope = api.c.post(f"/api/cases/{cid}/evidence", json={"fixture_id": "R99", "expected_version": 1}, headers=api.h(key=True))
    assert nope.status_code in (409, 422)


def test_one_active_run_per_case(env, api):
    app, _, _ = env
    cid = api.create_case()
    gate = threading.Event()
    app.state.run_options = {"before_node": lambda name: gate.wait(5)}
    try:
        first = api.c.post(f"/api/cases/{cid}/investigate", json={**HUB, "expected_version": 1}, headers=api.h(key=True))
        assert first.status_code == 200
        second = api.c.post(f"/api/cases/{cid}/investigate", json={**HUB, "expected_version": 1}, headers=api.h(key=True))
        assert second.status_code == 409 and second.json()["error"]["code"] == "RUN_ACTIVE"
    finally:
        gate.set()
        app.state.run_options = {}
    assert api.wait(cid, first.json()["run_id"])["status"] == "completed"


def test_other_scenarios_do_not_force_the_hub_narrative(api):
    mh = api.create_case("missing_history")
    run = api.investigate(mh, scope={"wallet": "W-M", "start_utc": "2026-03-14T00:00:00Z", "end_utc": "2026-03-15T00:00:00Z"})
    fs = api.c.get(f"/api/cases/{mh}/findings?run_id={run['run_id']}", headers=api.h()).json()["findings"]
    assert len(fs) == 1 and "W-M sent 400 TXU" in fs[0]["claim"]
    assert any("G01" in u for u in fs[0]["uncertainty"]) and fs[0]["alternatives"][0]["record_ids"] == ["G01"]
    np_ = api.create_case("normal_payments")
    run = api.investigate(np_, scope={"wallet": "W-S", "start_utc": "2026-03-13T00:00:00Z", "end_utc": "2026-03-14T00:00:00Z"})
    assert run["status"] == "completed"
    assert api.c.get(f"/api/cases/{np_}/findings?run_id={run['run_id']}", headers=api.h()).json()["findings"] == []
    rep = api.c.get(f"/api/cases/{np_}/report?run_id={run['run_id']}", headers=api.h()).json()
    assert rep["no_review_worthy_pattern"] is True


def test_untrusted_text_is_escaped_in_html(api):
    cid = api.create_case()
    run = api.investigate(cid)
    rev = api.c.post(f"/api/cases/{cid}/review", json={"run_id": run["run_id"], "decision": "return",
                                                       "note": "<script>alert(1)</script>"}, headers=api.h(key=True))
    assert rev.status_code == 200
    html = api.c.get(f"/api/cases/{cid}/report?run_id={run['run_id']}&format=html", headers=api.h()).text
    assert "<script>" not in html


def test_case_list_contract(api):
    cid = api.create_case()
    cases = api.c.get("/api/cases", headers=api.h()).json()
    assert cases[0]["case_id"] == cid and cases[0]["releasable"] == ["R05"] and cases[0]["current_version"] == 1
    assert cases[0]["suggested_scope"]["wallet"] == "W-H" and 100 <= cases[0]["transfer_count"] <= 300
    assert str(uuid.UUID(api.h(key=True)["Idempotency-Key"]))
