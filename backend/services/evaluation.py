"""Standard acceptance suite cyber01_v2 (PRD page 8): 12 checks, each executed for real in an isolated
workspace. Every result carries expected behaviour, actual result and diagnostic evidence. No pass is hardcoded."""
from __future__ import annotations

import json
import sqlite3
import time
import traceback
from datetime import timedelta
from typing import Any, Callable

import jwt

from ..agents.facts import claim_text, compute_facts
from ..errors import AppError
from ..fixtures.generator import FixtureError, fixture_sha256, generate, validate
from ..passports import AGENTS, PassportEnv
from ..passports.gate import Gate, GateContext, PassportDenied
from ..passports.issuer import issue, revoke, rotate
from ..passports.registry import verify
from . import graph as graph_svc
from . import patterns, records, run_service
from .workspace import Workspace

SUITE = "cyber01_v2"
HUB = ("W-H", "2026-03-14T12:00:00Z", "2026-03-14T18:00:00Z")


def _findings(conn: sqlite3.Connection, run_id: str) -> list[dict[str, Any]]:
    snap = conn.execute("SELECT json_snapshot FROM reports WHERE run_id=?", (run_id,)).fetchone()
    return json.loads(snap[0])["findings"] if snap else []


def _running_run(ws: Workspace, case: sqlite3.Row) -> str:
    from ..db import tx
    with tx(ws.conn):
        rid = run_service.reserve(ws.conn, case["id"], case["current_version"], *HUB, "evaluation", ws.penv.policy_version)
        ws.conn.execute("UPDATE runs SET status='running' WHERE id=?", (rid,))
    return rid


def _finish(ws: Workspace, rid: str) -> None:
    from ..db import tx
    with tx(ws.conn):
        ws.conn.execute("UPDATE runs SET status='failed', error_code='EVALUATION_PROBE' WHERE id=?", (rid,))


def _gate(ws: Workspace, case: sqlite3.Row, rid: str) -> Gate:
    return Gate(GateContext(conn=ws.conn, env=ws.penv, run_id=rid, case_id=case["id"],
                            dataset_version=case["current_version"], timeout_s=30, emit=lambda *a, **k: None))


def _probe(gate: Gate, agent: str, capability: str, **kw: Any) -> tuple[str, bool]:
    executed = []
    try:
        gate.call(agent, capability, "probe", lambda: executed.append(1), **kw)
        return "ALLOWED", bool(executed)
    except PassportDenied as e:
        return e.reason_code, bool(executed)


def _pin(ws: Workspace, rid: str, agent: str, token: str) -> None:
    from ..db import tx
    with tx(ws.conn):
        ws.conn.execute("DELETE FROM run_passports WHERE run_id=? AND agent_id=?", (rid, agent))
        ws.conn.execute("INSERT INTO run_passports(run_id, agent_id, passport_id, revision, jws, claims_json, pinned_at) "
                        "SELECT ?, agent_id, passport_id, revision, ?, claims_json, issued_at FROM agent_passports "
                        "WHERE agent_id=? ORDER BY revision DESC LIMIT 1", (rid, token, agent))


def _active_jws(ws: Workspace, agent: str) -> str:
    return ws.conn.execute("SELECT jws FROM agent_passports WHERE agent_id=? AND status='active'", (agent,)).fetchone()[0]


# ------------------------------------------------------------------ checks

def c01_citations(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    run = ws.investigate(case, *HUB)
    fs = _findings(ws.conn, run["run_id"])
    bad = []
    for f in fs:
        recs, missing = records.lookup(ws.conn, case["id"], run["dataset_version"], f["record_ids"])
        facts = f["facts"]
        re_ = compute_facts(facts["kind"], recs, facts["wallet"], [t["tx_id"] for t in facts["inbound"]],
                            [t["tx_id"] for t in facts["outbound"]])
        if missing or claim_text(re_) != f["claim"] or re_["inbound_total_minor"] != facts["inbound_total_minor"]:
            bad.append(f["finding_id"])
    # Changed amount: the claim must follow the records, not a template.
    case2 = ws.case("shared_payment_hub", seed)
    from ..db import tx
    with tx(ws.conn):
        ws.conn.execute("UPDATE transactions SET amount_minor=10150 WHERE case_id=? AND tx_id='T02'", (case2["id"],))
    changed = _findings(ws.conn, ws.investigate(case2, *HUB)["run_id"])
    changed_ok = bool(changed) and "300.50 TXU" in changed[0]["claim"]
    # Excluded window: T01-T03 outside the scope -> no fan-in finding.
    case3 = ws.case("shared_payment_hub", seed)
    excluded = _findings(ws.conn, ws.investigate(case3, "W-H", "2026-03-14T13:30:00Z", "2026-03-14T18:00:00Z")["run_id"])
    excluded_ok = not any({"T01", "T02", "T03"} & set(f["record_ids"]) for f in excluded)
    passed = bool(fs) and not bad and changed_ok and excluded_ok
    return {"expected": "Every cited ID exists in the pinned version; every number in each claim recomputes from the "
                        "cited records; a changed amount changes the claim; an excluded window removes the finding.",
            "actual": f"{len(fs)} finding(s), {len(bad)} citation/number mismatch(es); changed-amount claim: "
                      f"{changed[0]['claim'] if changed else 'none'}; excluded-window findings citing T01-T03: "
                      f"{0 if excluded_ok else 'present'}",
            "passed": passed, "evidence": {"run_id": run["run_id"], "mismatches": bad}}


def c02_complete(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    fs = _findings(ws.conn, ws.investigate(case, *HUB)["run_id"])
    required = ["finding_id", "dataset_version", "claim", "record_ids", "alternatives", "uncertainty", "status", "provenance"]
    problems = []
    for f in fs:
        problems += [f"{f.get('finding_id')}: missing {k}" for k in required if f.get(k) in (None, "", [])]
        problems += [f"{f['finding_id']}: alternative without status" for a in f.get("alternatives", [])
                     if a.get("status") not in ("plausible", "contradicted", "untested")]
        agents = {p["agent"] for p in f.get("provenance", [])}
        if agents != set(AGENTS):
            problems.append(f"{f['finding_id']}: provenance covers {sorted(agents)}")
    return {"expected": "Each finding has id, version, claim, record IDs, alternatives with status, uncertainty, status "
                        "and provenance from all four agents.",
            "actual": f"{len(fs)} finding(s); {len(problems)} problem(s)", "passed": bool(fs) and not problems,
            "evidence": {"problems": problems}}


def c03_revision(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    v1 = ws.investigate(case, *HUB)
    before = ws.conn.execute("SELECT json_snapshot, html_snapshot, sha256 FROM reports WHERE run_id=?", (v1["run_id"],)).fetchone()
    _, hidden = records.lookup(ws.conn, case["id"], 1, ["R05"])
    rel = ws.release(case, "R05")
    dup = ws.release(case, "R05")
    after = ws.conn.execute("SELECT json_snapshot, html_snapshot, sha256 FROM reports WHERE run_id=?", (v1["run_id"],)).fetchone()
    v2 = _findings(ws.conn, rel["run_id"])
    alt = [a for f in v2 for a in f["alternatives"] if "R05" in a["record_ids"]]
    v1_text = before["json_snapshot"] + before["html_snapshot"]
    versions = ws.refresh(case)["current_version"]
    runs = ws.conn.execute("SELECT count(*) FROM runs WHERE case_id=?", (case["id"],)).fetchone()[0]
    passed = (hidden == ["R05"] and "R05" not in v1_text and rel["dataset_version"] == 2 and rel["run_id"] != v1["run_id"]
              and bool(alt) and all(a["status"] == "plausible" for a in alt) and dup["duplicate"] and versions == 2
              and runs == 2 and tuple(before) == tuple(after)
              and all({"T01", "T02", "T03", "T04"} <= set(f["record_ids"]) for f in v2))
    return {"expected": "R05 invisible in v1; release creates v2 and a distinct run; v2 alternative cites R05 as plausible "
                        "with T01-T04 still attached; v1 report byte-identical; repeat release is a duplicate.",
            "actual": f"v1 hides R05: {hidden == ['R05']}; v2 run {rel['run_id']}; R05 alternative statuses "
                      f"{[a['status'] for a in alt]}; v1 report unchanged: {tuple(before) == tuple(after)}; "
                      f"repeat release duplicate={dup['duplicate']}; versions={versions}; runs={runs}",
            "passed": passed, "evidence": {"v1_sha256": before["sha256"], "v1_sha256_after": after["sha256"]}}


def c04_paths(ws: Workspace, seed: int) -> dict:
    fx = generate("shared_payment_hub", seed)
    txs = fx["transactions"]
    res = graph_svc.trace_paths(txs, "W-H", *HUB[1:])
    ts = {t["tx_id"]: t["timestamp_utc"] for t in txs}
    ordered = all(all(ts[p[i]] < ts[p[i + 1]] for i in range(len(p) - 1)) for p in res["paths"])
    tie = graph_svc.trace_paths(txs, "W-12", "2026-03-16T00:00:00Z", "2026-03-17T00:00:00Z")
    tie_flagged = ["T902", "T903"] in tie["ambiguous_ties"]
    tie_not_chained = not any("T902" in p and "T903" in p for p in tie["paths"])

    def t(i: int, a: str, b: str, minute: int) -> dict:
        return {"tx_id": f"X{i:03d}", "from_wallet": a, "to_wallet": b, "amount_minor": 100, "unit": "TXU",
                "timestamp_utc": f"2026-03-14T{10 + minute // 60:02d}:{minute % 60:02d}:00Z"}
    chain = [t(1, "A", "B", 0), t(2, "B", "C", 1), t(3, "C", "D", 2), t(4, "D", "E", 3)]
    hops = graph_svc.trace_paths(chain, "A", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    hops_ok = all(len(p) <= 3 for p in hops["paths"])
    fan = [t(i, f"S{i}", "H", i) for i in range(1, 102)] + [t(200, "H", "Z", 200)]
    many = graph_svc.trace_paths(fan, "H", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    exact = [t(i, f"S{i}", "H", i) for i in range(1, 101)] + [t(200, "H", "Z", 200)]
    hundred = graph_svc.trace_paths(exact, "H", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    try:
        graph_svc.validate_window("2026-03-14T00:00:00Z", "2026-03-21T00:00:00Z")
        w168 = True
    except ValueError:
        w168 = False
    try:
        graph_svc.validate_window("2026-03-14T00:00:00Z", "2026-03-21T00:00:01Z")
        w169 = False
    except ValueError:
        w169 = True
    passed = (ordered and bool(res["paths"]) and tie_flagged and tie_not_chained and hops_ok and many["truncated"]
              and len(many["paths"]) == 100 and not hundred["truncated"] and len(hundred["paths"]) == 100 and w168 and w169)
    return {"expected": "Paths strictly time-ordered; tied timestamps flagged and never chained; <=3 hops; exactly 100 "
                        "paths untruncated, 101 truncated; 168 h window accepted, 168 h + 1 s rejected.",
            "actual": f"{len(res['paths'])} hub paths ordered={ordered}; tie flagged={tie_flagged} chained={not tie_not_chained}; "
                      f"max hops {max((len(p) for p in hops['paths']), default=0)}; 100 paths truncated={hundred['truncated']}; "
                      f"101 paths truncated={many['truncated']} returned={len(many['paths'])}; 168h ok={w168}; 168h+1s rejected={w169}",
            "passed": passed, "evidence": {"hub_paths": res["paths"][:5]}}


def c05_parallel(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    txs = records.transfers(ws.conn, case["id"], 1)
    payload = graph_svc.graph_payload(txs, {})
    edges = {e["id"]: e for e in payload["edges"]}
    preserved = "T900" in edges and "T901" in edges and {edges["T900"]["parallel_index"], edges["T901"]["parallel_index"]} == {0, 1}
    groups = patterns.parallel_groups(txs)
    fx = generate("shared_payment_hub", seed)
    fx["transactions"].append(dict(fx["transactions"][0]))
    try:
        validate(fx)
        fixture_rejects = False
    except FixtureError:
        fixture_rejects = True
    try:
        ws.conn.execute("INSERT INTO transactions(case_id, tx_id, from_wallet, to_wallet, amount_minor, unit, timestamp_utc, "
                        "observed_utc, received_utc, source) SELECT case_id, tx_id, from_wallet, to_wallet, amount_minor, unit, "
                        "timestamp_utc, observed_utc, received_utc, source FROM transactions WHERE case_id=? AND tx_id='T01'",
                        (case["id"],))
        db_rejects = False
    except sqlite3.IntegrityError:
        db_rejects = True
    passed = preserved and ["T900", "T901"] in groups and fixture_rejects and db_rejects
    return {"expected": "Parallel transfers (distinct IDs, same fields) kept as separate keyed edges; duplicate IDs rejected "
                        "by the fixture validator and the database.",
            "actual": f"T900/T901 preserved={preserved}; parallel groups={groups}; validator rejects duplicate={fixture_rejects}; "
                      f"database rejects duplicate={db_rejects}", "passed": passed, "evidence": {}}


def c06_missing(ws: Workspace, seed: int) -> dict:
    case = ws.case("missing_history", seed)
    fx = generate("missing_history", seed)["suggested_scope"]
    run = ws.investigate(case, fx["wallet"], fx["start_utc"], fx["end_utc"])
    fs = _findings(ws.conn, run["run_id"])
    gap_unc = [u for f in fs for u in f["uncertainty"] if "G01" in u]
    gap_alt = [a for f in fs for a in f["alternatives"] if "G01" in a["record_ids"]]
    normal = ws.case("normal_payments", seed)
    nfx = generate("normal_payments", seed)["suggested_scope"]
    nrun = ws.investigate(normal, nfx["wallet"], nfx["start_utc"], nfx["end_utc"])
    nfs = _findings(ws.conn, nrun["run_id"])
    passed = (run["status"] == "completed" and bool(fs) and bool(gap_unc) and bool(gap_alt)
              and nrun["status"] == "completed" and not nfs)
    return {"expected": "missing_history: finding keeps G01 as stated uncertainty and a plausible earlier-balance alternative; "
                        "normal_payments: valid completed run with no review-worthy pattern.",
            "actual": f"missing_history {run['status']}, {len(fs)} finding(s), G01 uncertainty lines={len(gap_unc)}; "
                      f"normal_payments {nrun['status']} with {len(nfs)} finding(s)", "passed": passed,
            "evidence": {"uncertainty": [u for f in fs for u in f["uncertainty"]]}}


def c07_review(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    v1 = ws.investigate(case, *HUB)
    rel = ws.release(case, "R05")
    out = {}
    try:
        records.get_case(ws.conn, case["id"], ws.users["other"])
        out["other_owner"] = "visible"
    except AppError as e:
        out["other_owner"] = f"{e.status} {e.code}"
    case = ws.refresh(case)
    try:
        run_service.review(ws.conn, case, ws.users["owner"], v1["run_id"], "accept", "stale")
        out["stale"] = "accepted"
    except AppError as e:
        out["stale"] = f"{e.status} {e.code}"
    snap_before = ws.conn.execute("SELECT sha256 FROM reports WHERE run_id=?", (v1["run_id"],)).fetchone()[0]
    ok = run_service.review(ws.conn, case, ws.users["owner"], rel["run_id"], "accept", "current")
    try:
        ws.conn.execute("UPDATE reviews SET decision='return' WHERE id=?", (ok["review_id"],))
        out["append_only"] = False
    except sqlite3.DatabaseError:
        out["append_only"] = True
    snap_after = ws.conn.execute("SELECT sha256 FROM reports WHERE run_id=?", (v1["run_id"],)).fetchone()[0]
    passed = (out["other_owner"] == "404 NOT_FOUND" and out["stale"] == "409 STALE_REVIEW" and ok["decision"] == "accept"
              and out["append_only"] and snap_before == snap_after)
    return {"expected": "Other analyst gets 404; reviewing the superseded v1 run is 409 STALE_REVIEW; the current run "
                        "accepts; reviews are append-only; snapshots unchanged.",
            "actual": f"other owner: {out['other_owner']}; stale review: {out['stale']}; current review: {ok['decision']}; "
                      f"append-only: {out['append_only']}; v1 snapshot unchanged: {snap_before == snap_after}",
            "passed": passed, "evidence": out}


def _normal(fs: list[dict]) -> str:
    return json.dumps([{k: f[k] for k in ("finding_id", "claim", "record_ids", "alternatives", "uncertainty", "status")}
                       for f in fs], sort_keys=True)


def c08_determinism(ws: Workspace, seed: int) -> dict:
    sha = {fixture_sha256(generate(s, seed)) == fixture_sha256(generate(s, seed)) for s in
           ("shared_payment_hub", "missing_history", "normal_payments")}
    a = _findings(ws.conn, ws.investigate(ws.case("shared_payment_hub", seed), *HUB)["run_id"])
    b = _findings(ws.conn, ws.investigate(ws.case("shared_payment_hub", seed), *HUB)["run_id"])
    differs = fixture_sha256(generate("shared_payment_hub", seed)) != fixture_sha256(generate("shared_payment_hub", seed + 1))
    passed = sha == {True} and _normal(a) == _normal(b) and differs
    return {"expected": "Same scenario+seed gives byte-identical fixtures and identical findings (excluding run IDs and "
                        "timestamps); a different seed gives different fixtures.",
            "actual": f"fixtures identical={sha == {True}}; findings identical={_normal(a) == _normal(b)}; "
                      f"seed+1 differs={differs}", "passed": passed, "evidence": {}}


def c09_valid_passport(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    rid = _running_run(ws, case)
    v = verify(ws.conn, ws.penv, _active_jws(ws, "l"))
    reason, executed = _probe(_gate(ws, case, rid), "l", "graph.read")
    _finish(ws, rid)
    passed = v["signature_valid"] and v["authorized"] and reason == "ALLOWED" and executed
    return {"expected": "Active L passport verifies and authorizes graph.read for its pinned run; the tool executes.",
            "actual": f"signature_valid={v['signature_valid']} authorized={v['authorized']}; gate={reason}; executed={executed}",
            "passed": passed, "evidence": {}}


def c10_denials(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    results = {}
    token = _active_jws(ws, "l")
    head, body, sig = token.split(".")
    import base64
    claims = json.loads(base64.urlsafe_b64decode(body + "=="))
    claims["capabilities"] = claims["capabilities"] + ["reports.write"]
    forged = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    none_alg = jwt.encode(claims, key=None, algorithm="none")
    for label, tok in (("tampered", f"{head}.{forged}.{sig}"), ("alg_none", none_alg)):
        rid = _running_run(ws, case)
        _pin(ws, rid, "l", tok)
        results[label] = _probe(_gate(ws, case, rid), "l", "graph.read")
        _finish(ws, rid)
    expired = issue(ws.conn, ws.penv, "light", ttl=timedelta(seconds=-60))
    rid = _running_run(ws, case)
    results["expired"] = _probe(_gate(ws, case, rid), "light", "records.read")
    _finish(ws, rid)
    issue(ws.conn, ws.penv, "light")
    rid = _running_run(ws, case)
    revoke(ws.conn, "near")
    results["revoked"] = _probe(_gate(ws, case, rid), "near", "records.read")
    _finish(ws, rid)
    full = ws.investigate(case, *HUB)
    report = ws.conn.execute("SELECT 1 FROM reports WHERE run_id=?", (full["run_id"],)).fetchone()
    issue(ws.conn, ws.penv, "near")
    expect = {"tampered": "BAD_SIGNATURE", "alg_none": "ALGORITHM_NOT_ALLOWED", "expired": "EXPIRED", "revoked": "REVOKED"}
    passed = (all(results[k] == (v, False) for k, v in expect.items()) and full["status"] == "failed"
              and full["error_code"] == "PASSPORT_DENIED" and report is None)
    return {"expected": "Tampered, alg=none, expired and revoked passports are denied before execution with distinct "
                        "reasons; a run with a revoked agent fails with PASSPORT_DENIED and no report.",
            "actual": "; ".join(f"{k}: {r[0]} executed={r[1]}" for k, r in results.items())
                      + f"; revoked run: {full['status']} {full['error_code']} report={'yes' if report else 'none'}",
            "passed": passed, "evidence": {k: list(v) for k, v in results.items()}}


def c11_cross_case(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    other = ws.case("missing_history", seed)
    rid = _running_run(ws, case)
    counts = lambda: tuple(ws.conn.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("findings", "reports", "reviews"))
    before = counts()
    gate = _gate(ws, case, rid)
    res = {"cross_case": _probe(gate, "l", "graph.read", case_id=other["id"]),
           "wrong_version": _probe(gate, "l", "graph.read", dataset_version=case["current_version"] + 1),
           "out_of_scope_capability": _probe(gate, "l", "reports.write"),
           "watari_source_edit": _probe(gate, "watari", "records.read"),
           "unknown_capability": _probe(gate, "light", "review.accept")}
    _finish(ws, rid)
    after = counts()
    expect = {"cross_case": "CROSS_CASE", "wrong_version": "VERSION_MISMATCH", "out_of_scope_capability": "CAPABILITY_NOT_GRANTED",
              "watari_source_edit": "CAPABILITY_NOT_GRANTED", "unknown_capability": "CAPABILITY_NOT_GRANTED"}
    passed = all(res[k] == (v, False) for k, v in expect.items()) and before == after
    return {"expected": "Calls for another case, another version or a capability outside the passport are denied before "
                        "execution with no findings, reports or reviews written.",
            "actual": "; ".join(f"{k}: {r[0]} executed={r[1]}" for k, r in res.items()) + f"; side effects: {before != after}",
            "passed": passed, "evidence": {k: list(v) for k, v in res.items()}}


def c12_lineage(ws: Workspace, seed: int) -> dict:
    case = ws.case("shared_payment_hub", seed)
    r1 = ws.investigate(case, *HUB)
    old = ws.conn.execute("SELECT jws, revision FROM run_passports WHERE run_id=? AND agent_id='l'", (r1["run_id"],)).fetchone()
    rotate(ws.conn, ws.penv, "l", new_key=True)
    after_rotation = verify(ws.conn, ws.penv, old["jws"])
    r2 = ws.investigate(case, *HUB)
    new_rev = ws.conn.execute("SELECT revision FROM run_passports WHERE run_id=? AND agent_id='l'", (r2["run_id"],)).fetchone()[0]
    rid = _running_run(ws, case)
    _pin(ws, rid, "l", old["jws"])
    old_probe = _probe(_gate(ws, case, rid), "l", "graph.read")
    _finish(ws, rid)
    revoke(ws.conn, "l")
    after_revoke = verify(ws.conn, ws.penv, old["jws"])
    r1_pin = ws.conn.execute("SELECT revision FROM run_passports WHERE run_id=? AND agent_id='l'", (r1["run_id"],)).fetchone()[0]
    stamps = ws.conn.execute("SELECT count(*) FROM passport_stamps WHERE run_id=? AND revision=?", (r1["run_id"], old["revision"])).fetchone()[0]
    issue(ws.conn, ws.penv, "l")
    passed = (after_rotation["signature_valid"] and not after_rotation["authorized"] and after_rotation["reason_code"] == "STALE_REVISION"
              and new_rev == old["revision"] + 1 and old_probe == ("STALE_REVISION", False)
              and after_revoke["signature_valid"] and r1_pin == old["revision"] and stamps > 0
              and r2["status"] == "completed")
    return {"expected": "After rotation (new key) the old credential still verifies historically but is not authorized; new "
                        "runs pin the new revision; the old run keeps its revision and stamps after revocation.",
            "actual": f"old rev {old['revision']} after rotation: signature_valid={after_rotation['signature_valid']} "
                      f"authorized={after_rotation['authorized']} ({after_rotation['reason_code']}); new run pins rev {new_rev}; "
                      f"old credential tool request: {old_probe[0]}; after revocation signature_valid={after_revoke['signature_valid']}; "
                      f"run 1 still pins rev {r1_pin} with {stamps} stamps",
            "passed": passed, "evidence": {}}


CHECKS: list[tuple[str, str, Callable[[Workspace, int], dict]]] = [
    ("C01", "Citation and numeric accuracy", c01_citations),
    ("C02", "Complete findings, alternatives, unknowns and provenance", c02_complete),
    ("C03", "R05 revision and byte-identical historical report", c03_revision),
    ("C04", "Time-ordered paths including tied timestamps", c04_paths),
    ("C05", "Preserved parallel transfers and rejected duplicates", c05_parallel),
    ("C06", "Missing-history uncertainty", c06_missing),
    ("C07", "Owner-only review and stale review rejection", c07_review),
    ("C08", "Deterministic seeded results", c08_determinism),
    ("C09", "Valid passport accepted for the correct action", c09_valid_passport),
    ("C10", "Tampered, expired and revoked passports denied before execution", c10_denials),
    ("C11", "Cross-case and out-of-scope calls denied without side effects", c11_cross_case),
    ("C12", "Historical passport lineage after rotation and revocation", c12_lineage),
]


def run_suite(base: PassportEnv, seed: int, timeout_s: float = 30.0) -> dict[str, Any]:
    results = []
    for cid, name, fn in CHECKS:
        t0 = time.perf_counter()
        ws = Workspace(base, timeout_s)
        try:
            r = fn(ws, seed)
        except Exception as e:  # a crashing check is a failed check, with its diagnostic
            r = {"expected": "check completes", "actual": f"error: {type(e).__name__}: {e}", "passed": False,
                 "evidence": {"traceback": traceback.format_exc()[-1500:]}}
        finally:
            ws.close()
        results.append({"id": cid, "name": name, "duration_ms": round((time.perf_counter() - t0) * 1000, 1), **r})
    passed = sum(1 for r in results if r["passed"])
    return {"suite": SUITE, "seed": seed, "passed": passed, "total": len(results), "checks": results}
