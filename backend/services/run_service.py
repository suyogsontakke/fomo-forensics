"""Run lifecycle: validate scope, reserve atomically, pin passports, execute on one background worker,
emit ordered events, commit report + findings + completion together, recover interrupted runs."""
from __future__ import annotations

import json
import logging
import sqlite3
import threading
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..agents.runtime import Runtime, Scope
from ..config import ENGINE_REVISION
from ..db import connect, tx, utcnow
from ..errors import AppError, conflict, not_found
from ..passports import AGENT_ORDER, AGENTS, PassportEnv
from ..passports.gate import Gate, GateContext
from . import graph as graph_svc
from . import records, reports

log = logging.getLogger("fomo.runs")


@dataclass
class RunEnv:
    db_path: Path | str
    penv: PassportEnv
    timeout_s: float = 30.0
    options: dict[str, Any] = field(default_factory=dict)
    reference_pack: Path | None = None


# ---------------------------------------------------------------- reservation

def validate_scope(conn: sqlite3.Connection, case: sqlite3.Row, wallet: str, start_utc: str, end_utc: str) -> None:
    if conn.execute("SELECT 1 FROM wallets WHERE case_id=? AND wallet_id=?", (case["id"], wallet)).fetchone() is None:
        raise AppError(422, "UNKNOWN_WALLET", f"Wallet {wallet} is not part of this case")
    try:
        graph_svc.validate_window(start_utc, end_utc)
    except ValueError as e:
        raise AppError(422, "INVALID_WINDOW", str(e), {"max_window_hours": graph_svc.WINDOW_HOURS})


def reserve(conn: sqlite3.Connection, case_id: int, version: int, wallet: str, start_utc: str, end_utc: str,
            trigger: str, policy_version: int) -> str:
    """Caller must hold a write transaction. Raises 409 if the case already has an active run."""
    run_id = f"run_{uuid.uuid4().hex[:12]}"
    try:
        conn.execute("INSERT INTO runs(id, case_id, dataset_version, status, wallet, start_utc, end_utc, trigger, "
                     "policy_version, engine_revision, created_at) VALUES (?,?,?, 'queued', ?,?,?,?,?,?,?)",
                     (run_id, case_id, version, wallet, start_utc, end_utc, trigger, policy_version,
                      ENGINE_REVISION, utcnow()))
    except sqlite3.IntegrityError:
        raise conflict("RUN_ACTIVE", "This case already has an active run; wait for it to finish")
    for row in conn.execute("SELECT agent_id, passport_id, revision, jws, claims_json FROM agent_passports "
                            "WHERE status='active'").fetchall():
        conn.execute("INSERT INTO run_passports(run_id, agent_id, passport_id, revision, jws, claims_json, pinned_at) "
                     "VALUES (?,?,?,?,?,?,?)", (run_id, row["agent_id"], row["passport_id"], row["revision"],
                                                row["jws"], row["claims_json"], utcnow()))
    return run_id


def run_summary(conn: sqlite3.Connection, run_id: str) -> dict[str, Any]:
    r = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    return {"run_id": r["id"], "case_id": r["case_id"], "status": r["status"], "dataset_version": r["dataset_version"],
            "scope": {"wallet": r["wallet"], "start_utc": r["start_utc"], "end_utc": r["end_utc"]},
            "trigger": r["trigger"], "retry_count": r["retry_count"], "error_code": r["error_code"],
            "error_message": r["error_message"], "created_at": r["created_at"], "started_at": r["started_at"],
            "finished_at": r["finished_at"], "policy_version": r["policy_version"], "engine_revision": r["engine_revision"]}


def start_investigation(conn: sqlite3.Connection, renv: RunEnv, case: sqlite3.Row, wallet: str, start_utc: str,
                        end_utc: str, expected_version: int) -> dict[str, Any]:
    validate_scope(conn, case, wallet, start_utc, end_utc)
    with tx(conn):
        current = conn.execute("SELECT current_version FROM cases WHERE id=?", (case["id"],)).fetchone()[0]
        if expected_version != current:
            raise conflict("STALE_VERSION", "Refresh case", expected_version=expected_version, current_version=current)
        run_id = reserve(conn, case["id"], current, wallet, start_utc, end_utc, "analyst", renv.penv.policy_version)
    submit(renv, run_id)
    return run_summary(conn, run_id)


def release_evidence(conn: sqlite3.Connection, renv: RunEnv, case: sqlite3.Row, fixture_id: str,
                     expected_version: int) -> dict[str, Any]:
    existing = conn.execute("SELECT introduced_version FROM records WHERE case_id=? AND record_id=?",
                            (case["id"], fixture_id)).fetchone()
    if existing is not None:  # releasing again never creates another version or run
        run = conn.execute("SELECT id FROM runs WHERE case_id=? AND trigger=? ORDER BY created_at LIMIT 1",
                           (case["id"], f"evidence:{fixture_id}")).fetchone()
        summary = run_summary(conn, run["id"]) if run else None
        return {"dataset_version": existing["introduced_version"], "run_id": summary and summary["run_id"],
                "status": summary and summary["status"], "duplicate": True}
    with tx(conn):
        current = conn.execute("SELECT current_version FROM cases WHERE id=?", (case["id"],)).fetchone()[0]
        if expected_version != current:
            raise conflict("STALE_VERSION", "Refresh case", expected_version=expected_version, current_version=current)
        prior = conn.execute("SELECT wallet, start_utc, end_utc FROM runs WHERE case_id=? AND status='completed' "
                             "AND dataset_version=? ORDER BY created_at DESC LIMIT 1", (case["id"], current)).fetchone()
        if prior is None:
            raise conflict("NO_COMPLETED_RUN", "Complete an investigation on the current version before releasing evidence")
        new_version = current + 1
        records.release_fixture(conn, case["id"], fixture_id, new_version, renv.reference_pack)
        conn.execute("UPDATE cases SET current_version=? WHERE id=?", (new_version, case["id"]))
        run_id = reserve(conn, case["id"], new_version, prior["wallet"], prior["start_utc"], prior["end_utc"],
                         f"evidence:{fixture_id}", renv.penv.policy_version)
    submit(renv, run_id)
    s = run_summary(conn, run_id)
    return {"dataset_version": new_version, "run_id": run_id, "status": s["status"], "duplicate": False}


def _cited_references(conn: sqlite3.Connection, case_id: int, version: int, findings: list[dict]) -> list[dict]:
    """Provenance of public references cited by alternatives, frozen into the report snapshot."""
    cited = {i for f in findings for a in f.get("alternatives", []) for i in a.get("reference_ids", [])}
    out = []
    for r in records.reference_records(conn, case_id, version):
        if r["record_id"] in cited:
            d = r["details"]
            out.append({"record_id": r["record_id"], "title": d["title"], "provider": d["provider"],
                        "endpoint": d["endpoint"], "answer_id": d["answer_id"], "retrieved_utc": d["retrieved_utc"],
                        "question": d["task"], "summary": d["summary"], "entry_sha256": d["entry_sha256"],
                        "sources": d["sources"], "introduced_version": r["introduced_version"]})
    return out


def review(conn: sqlite3.Connection, case: sqlite3.Row, analyst_id: int, run_id: str, decision: str, note: str) -> dict:
    with tx(conn):
        run = conn.execute("SELECT * FROM runs WHERE id=? AND case_id=?", (run_id, case["id"])).fetchone()
        if run is None:
            raise not_found("Run")
        current = conn.execute("SELECT current_version FROM cases WHERE id=?", (case["id"],)).fetchone()[0]
        latest = conn.execute("SELECT id FROM runs WHERE case_id=? AND status='completed' AND dataset_version=? "
                              "ORDER BY finished_at DESC, created_at DESC LIMIT 1", (case["id"], current)).fetchone()
        if run["status"] != "completed" or latest is None or latest["id"] != run_id:
            raise conflict("STALE_REVIEW", "Only the latest completed report for the current dataset version can be reviewed",
                           current_version=current, latest_run_id=latest["id"] if latest else None)
        now = utcnow()
        cur = conn.execute("INSERT INTO reviews(case_id, run_id, analyst_id, decision, note, created_at) VALUES (?,?,?,?,?,?)",
                           (case["id"], run_id, analyst_id, decision, note, now))
        seq = conn.execute("SELECT coalesce(max(seq),0)+1 FROM events WHERE run_id=?", (run_id,)).fetchone()[0]
        conn.execute("INSERT INTO events(case_id, run_id, seq, type, agent, decision, outcome, rationale, created_at) "
                     "VALUES (?,?,?, 'review.recorded', 'analyst', ?, ?, ?, ?)",
                     (case["id"], run_id, seq, decision, decision, note[:500], now))
    return {"review_id": cur.lastrowid, "run_id": run_id, "decision": decision, "note": note, "created_at": now}


# ---------------------------------------------------------------- worker

_executor: ThreadPoolExecutor | None = None
_futures: dict[str, Future] = {}
_lock = threading.Lock()


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="fomo-run")
        return _executor


def submit(renv: RunEnv, run_id: str) -> Future:
    fut = _get_executor().submit(execute, renv, run_id)
    _futures[run_id] = fut
    return fut


def wait(run_id: str, timeout: float = 60) -> None:
    fut = _futures.get(run_id)
    if fut:
        fut.result(timeout=timeout)


def shutdown() -> None:
    global _executor
    with _lock:
        if _executor is not None:
            _executor.shutdown(wait=True)
            _executor = None


def reconcile(conn: sqlite3.Connection) -> int:
    """Startup recovery: runs left queued/running by a crash are failed with INTERRUPTED (no report)."""
    with tx(conn):
        rows = conn.execute("SELECT id, case_id FROM runs WHERE status IN ('queued','running')").fetchall()
        for r in rows:
            seq = conn.execute("SELECT coalesce(max(seq),0)+1 FROM events WHERE run_id=?", (r["id"],)).fetchone()[0]
            conn.execute("UPDATE runs SET status='failed', error_code='INTERRUPTED', error_message=?, finished_at=? "
                         "WHERE id=?", ("Run interrupted by a server restart", utcnow(), r["id"]))
            conn.execute("INSERT INTO events(case_id, run_id, seq, type, outcome, rationale, created_at) "
                         "VALUES (?,?,?, 'run.failed', 'INTERRUPTED', 'Recovered at startup; no report produced', ?)",
                         (r["case_id"], r["id"], seq, utcnow()))
        for table in ("evaluations", "benchmarks"):
            conn.execute(f"UPDATE {table} SET status='failed', finished_at=?, "
                         f"results_json=coalesce(results_json, '{{\"error\": \"INTERRUPTED\"}}') WHERE status='running'",
                         (utcnow(),))
    return len(rows)


# ---------------------------------------------------------------- execution

def execute(renv: RunEnv, run_id: str) -> None:
    conn = connect(renv.db_path)
    try:
        _execute(conn, renv, run_id)
    except Exception:  # never leave a run active; never leak internals to clients
        log.exception("run %s crashed", run_id)
        with tx(conn):
            conn.execute("UPDATE runs SET status='failed', error_code='INTERNAL_ERROR', "
                         "error_message='Unexpected engine error', finished_at=? WHERE id=? AND status IN ('queued','running')",
                         (utcnow(), run_id))
    finally:
        conn.close()


def _execute(conn: sqlite3.Connection, renv: RunEnv, run_id: str) -> None:
    run = conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    case = conn.execute("SELECT * FROM cases WHERE id=?", (run["case_id"],)).fetchone()
    seq = [conn.execute("SELECT coalesce(max(seq),0) FROM events WHERE run_id=?", (run_id,)).fetchone()[0]]

    def insert_event(type_: str, agent: str | None = None, tool: str | None = None, decision: str | None = None,
                     record_ids: list[str] | None = None, outcome: str | None = None, rationale: str | None = None) -> None:
        seq[0] += 1
        conn.execute("INSERT INTO events(case_id, run_id, seq, type, agent, tool, decision, record_ids_json, outcome, "
                     "rationale, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                     (case["id"], run_id, seq[0], type_, agent, tool, decision, json.dumps((record_ids or [])[:200]),
                      outcome, (rationale or "")[:1000], utcnow()))

    def emit(type_: str, **kw: Any) -> None:
        with tx(conn):
            insert_event(type_, **kw)

    with tx(conn):
        conn.execute("UPDATE runs SET status='running', started_at=? WHERE id=?", (utcnow(), run_id))
        insert_event("run.started", agent="analyst", outcome=run["trigger"],
                     rationale=f"Scope {run['wallet']} {run['start_utc']}..{run['end_utc']} on dataset v{run['dataset_version']}")
    pinned = {r["agent_id"]: {"passport_id": r["passport_id"], "revision": r["revision"],
                              "claims": json.loads(r["claims_json"])}
              for r in conn.execute("SELECT * FROM run_passports WHERE run_id=?", (run_id,))}
    emit("preflight.passed", agent="analyst", outcome="pinned",
         rationale="Owner authenticated; scope validated; pinned dataset v{} and passports {}".format(
             run["dataset_version"], ", ".join(f"{p['passport_id']} r{p['revision']}" for p in pinned.values()) or "none"))

    ctx = GateContext(conn=conn, env=renv.penv, run_id=run_id, case_id=case["id"],
                      dataset_version=run["dataset_version"], timeout_s=renv.timeout_s, emit=emit)
    scope = Scope(case["id"], run_id, run["dataset_version"], run["wallet"], run["start_utc"], run["end_utc"])

    def commit(*, findings: list[dict], trace: dict, mode: str, retry_count: int) -> None:
        now = utcnow()
        snap = reports.build_snapshot(
            case={"case_id": case["id"], "scenario": case["scenario"], "seed": case["seed"],
                  "fixture_sha256": case["fixture_sha256"]},
            run={"run_id": run_id, "dataset_version": run["dataset_version"], "wallet": run["wallet"],
                 "start_utc": run["start_utc"], "end_utc": run["end_utc"], "trigger": run["trigger"],
                 "policy_version": run["policy_version"], "engine_revision": run["engine_revision"]},
            findings=findings, trace=trace,
            references=_cited_references(conn, case["id"], run["dataset_version"], findings),
            passports=[{"agent_id": a, "name": AGENTS[a]["name"], "passport_id": pinned[a]["passport_id"],
                        "revision": pinned[a]["revision"], "capabilities": pinned[a]["claims"]["capabilities"]}
                       for a in AGENT_ORDER if a in pinned],
            stamps_summary={"checks": ctx.stats.checks, "denied": ctx.stats.denials,
                            "allowed": ctx.stats.checks - ctx.stats.denials},
            mode=mode, retry_count=retry_count, generated_at=now)
        json_text = reports.canonical(snap)
        html = reports.render_html(snap)
        with tx(conn):
            for f in findings:
                conn.execute("INSERT INTO findings(run_id, finding_id, dataset_version, claim, record_ids_json, "
                             "alternatives_json, uncertainty_json, status, provenance_json, facts_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
                             (run_id, f["finding_id"], f["dataset_version"], f["claim"], json.dumps(f["record_ids"]),
                              json.dumps(f["alternatives"]), json.dumps(f["uncertainty"]), f["status"],
                              json.dumps(f["provenance"]), json.dumps({"facts": f["facts"], "checks": f.get("checks", {}),
                                                                       "paths": f.get("paths", []),
                                                                       "candidate_id": f.get("candidate_id")})))
            conn.execute("INSERT INTO reports(run_id, case_id, dataset_version, json_snapshot, html_snapshot, sha256, "
                         "created_at) VALUES (?,?,?,?,?,?,?)", (run_id, case["id"], run["dataset_version"], json_text,
                                                              html, reports.digest(json_text), now))
            insert_event("report.committed", agent="watari", decision="commit",
                         record_ids=sorted({i for f in findings for i in f["record_ids"]}),
                         outcome=f"{len(findings)} finding(s)", rationale="Report, findings, provenance and audit committed atomically; awaiting analyst review")
            conn.execute("UPDATE runs SET status='completed', retry_count=?, finished_at=? WHERE id=?",
                         (retry_count, now, run_id))

    def on_fail(error: dict) -> None:
        with tx(conn):
            insert_event("run.failed", agent=error.get("agent"), tool=error.get("tool"), decision="fail",
                         outcome=error["code"], rationale=error.get("message", ""))
            conn.execute("UPDATE runs SET status='failed', error_code=?, error_message=?, finished_at=? WHERE id=?",
                         (error["code"], error.get("message", "")[:500], utcnow(), run_id))

    options = dict(renv.options, on_fail=on_fail)
    rt = Runtime(gate=Gate(ctx), scope=scope, emit=emit, commit=commit,
                 pinned={a: {"passport_id": p["passport_id"], "revision": p["revision"]} for a, p in pinned.items()},
                 options=options)
    from ..workflow import GRAPHS
    mode = renv.options.get("mode", "full")
    final = GRAPHS[mode].invoke({"case_id": case["id"], "run_id": run_id, "dataset_version": run["dataset_version"],
                                 "wallet": run["wallet"], "start_utc": run["start_utc"], "end_utc": run["end_utc"],
                                 "retry_count": 0, "path": []},
                                config={"configurable": {"runtime": rt}, "recursion_limit": 40})
    with tx(conn):
        conn.execute("UPDATE runs SET retry_count=? WHERE id=?", (final.get("retry_count", 0), run_id))
    renv.options.setdefault("_last", {})[run_id] = {"path": final.get("path", []), "gate": vars(ctx.stats)}
