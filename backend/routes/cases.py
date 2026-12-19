from __future__ import annotations

import json
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import JSONResponse

from .. import references as refs
from ..deps import conn_dep, current_user, penv_dep, run_env_dep
from ..errors import AppError, not_found
from ..fixtures.generator import generate
from ..passports import registry
from ..schemas import (CaseCreateIn, CaseCreateOut, CaseOut, EvidenceIn, EvidenceOut, InvestigateIn, ReviewIn,
                       ReviewOut, RunDetailOut, RunOut)
from ..services import graph as graph_svc
from ..services import records, reports, run_service
from ..services.idempotency import run_idempotent

router = APIRouter(prefix="/cases", tags=["cases"])


def _case_out(conn, row, available: dict | None = None) -> dict:
    fx = generate(row["scenario"], row["seed"])
    available = available or {}
    released = [r["record_id"] for r in conn.execute(
        "SELECT record_id FROM records WHERE case_id=? AND introduced_version>1 ORDER BY record_id", (row["id"],))]
    latest = conn.execute("SELECT id FROM runs WHERE case_id=? ORDER BY created_at DESC LIMIT 1", (row["id"],)).fetchone()
    count = conn.execute("SELECT count(*) FROM transactions WHERE case_id=? AND introduced_version<=?",
                         (row["id"], row["current_version"])).fetchone()[0]
    return {"case_id": row["id"], "scenario": row["scenario"], "seed": row["seed"],
            "current_version": row["current_version"], "created_at": row["created_at"], "brief": fx["brief"],
            "suggested_scope": fx["suggested_scope"], "releasable": [r["record_id"] for r in fx["releasable"]] + sorted(available),
            "references": [{"record_id": k, "title": e["title"], "retrieved_utc": e["retrieved_utc"],
                            "source_count": len(e["sources"]), "provider": e["provider"]}
                           for k, e in sorted(available.items())],
            "released": released, "latest_run": run_service.run_summary(conn, latest["id"]) if latest else None,
            "transfer_count": count}


def _json(status: int, payload, replayed: bool) -> JSONResponse:
    return JSONResponse(payload, status_code=status, headers={"Idempotent-Replayed": "true"} if replayed else None)


def _run(conn, case_id: int, run_id: str):
    row = conn.execute("SELECT * FROM runs WHERE id=? AND case_id=?", (run_id, case_id)).fetchone()
    if row is None:
        raise not_found("Run")
    return row


def _resolve_run(conn, case, run_id: str | None):
    if run_id:
        return _run(conn, case["id"], run_id)
    row = conn.execute("SELECT * FROM runs WHERE case_id=? AND status='completed' ORDER BY finished_at DESC LIMIT 1",
                       (case["id"],)).fetchone()
    if row is None:
        raise not_found("Completed run")
    return row


@router.get("", response_model=list[CaseOut])
def list_cases(user=Depends(current_user), conn=Depends(conn_dep), renv=Depends(run_env_dep)):
    rows = conn.execute("SELECT * FROM cases WHERE owner_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    available = refs.releasable(renv.reference_pack) if renv.reference_pack else {}
    return [_case_out(conn, r, available) for r in rows]


@router.post("", status_code=201, response_model=CaseCreateOut)
def create_case(body: CaseCreateIn, user=Depends(current_user), conn=Depends(conn_dep),
                idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    status, payload, replayed = run_idempotent(
        conn, user["id"], "cases.create", idempotency_key, body.model_dump(),
        lambda: (201, records.create_case(conn, user["id"], body.scenario, body.seed)))
    return _json(status, payload, replayed)


@router.get("/{case_id}/graph")
def case_graph(case_id: int, version: int | None = Query(default=None, ge=1), user=Depends(current_user),
               conn=Depends(conn_dep)):
    case = records.get_case(conn, case_id, user["id"])
    v = records.check_version(case, version)
    payload = graph_svc.graph_payload(records.transfers(conn, case_id, v), records.wallets(conn, case_id))
    return {"case_id": case_id, "dataset_version": v, **payload}


@router.get("/{case_id}/records")
def case_records(case_id: int, version: int | None = Query(default=None, ge=1),
                 ids: list[str] | None = Query(default=None, max_length=200), wallet: str | None = Query(default=None),
                 user=Depends(current_user), conn=Depends(conn_dep)):
    case = records.get_case(conn, case_id, user["id"])
    v = records.check_version(case, version)
    if ids:
        found, missing = records.lookup(conn, case_id, v, ids)
    else:
        found = records.transfers(conn, case_id, v, wallet) + records.context_records(conn, case_id, v, wallet)
        missing = []
    return {"case_id": case_id, "dataset_version": v, "records": found, "missing_ids": missing}


@router.post("/{case_id}/investigate", response_model=RunOut)
def investigate(case_id: int, body: InvestigateIn, user=Depends(current_user), conn=Depends(conn_dep),
                renv=Depends(run_env_dep), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    case = records.get_case(conn, case_id, user["id"])
    status, payload, replayed = run_idempotent(
        conn, user["id"], f"cases.{case_id}.investigate", idempotency_key, body.model_dump(),
        lambda: (200, run_service.start_investigation(conn, renv, case, body.wallet, body.start_utc, body.end_utc,
                                                      body.expected_version)))
    return _json(status, payload, replayed)


@router.get("/{case_id}/runs", response_model=list[RunOut])
def list_runs(case_id: int, user=Depends(current_user), conn=Depends(conn_dep)):
    records.get_case(conn, case_id, user["id"])
    rows = conn.execute("SELECT id FROM runs WHERE case_id=? ORDER BY created_at DESC", (case_id,)).fetchall()
    return [run_service.run_summary(conn, r["id"]) for r in rows]


@router.get("/{case_id}/runs/{run_id}", response_model=RunDetailOut)
def run_detail(case_id: int, run_id: str, user=Depends(current_user), conn=Depends(conn_dep)):
    case = records.get_case(conn, case_id, user["id"])
    run = _run(conn, case_id, run_id)
    out = run_service.run_summary(conn, run_id)
    out["reviews"] = [dict(r) for r in conn.execute(
        "SELECT r.id AS review_id, r.decision, r.note, r.created_at, u.username AS analyst FROM reviews r "
        "JOIN users u ON u.id = r.analyst_id WHERE r.run_id=? ORDER BY r.id", (run_id,))]
    rep = conn.execute("SELECT sha256 FROM reports WHERE run_id=?", (run_id,)).fetchone()
    out["report_sha256"] = rep["sha256"] if rep else None
    out["pinned_passports"] = [{"agent_id": r["agent_id"], "passport_id": r["passport_id"], "revision": r["revision"]}
                               for r in conn.execute("SELECT * FROM run_passports WHERE run_id=? ORDER BY agent_id", (run_id,))]
    latest = conn.execute("SELECT id FROM runs WHERE case_id=? AND status='completed' AND dataset_version=? "
                          "ORDER BY finished_at DESC, created_at DESC LIMIT 1", (case_id, run["dataset_version"])).fetchone()
    out["is_latest_for_version"] = bool(latest and latest["id"] == run_id)
    out["reviewable"] = out["is_latest_for_version"] and run["dataset_version"] == case["current_version"]
    return out


@router.get("/{case_id}/findings")
def findings(case_id: int, run_id: str | None = Query(default=None), user=Depends(current_user), conn=Depends(conn_dep)):
    case = records.get_case(conn, case_id, user["id"])
    run = _resolve_run(conn, case, run_id)
    rows = conn.execute("SELECT * FROM findings WHERE run_id=? ORDER BY finding_id", (run["id"],)).fetchall()
    out = []
    for r in rows:
        extra = json.loads(r["facts_json"])
        out.append({"finding_id": r["finding_id"], "dataset_version": r["dataset_version"], "claim": r["claim"],
                    "record_ids": json.loads(r["record_ids_json"]), "alternatives": json.loads(r["alternatives_json"]),
                    "uncertainty": json.loads(r["uncertainty_json"]), "status": r["status"],
                    "provenance": json.loads(r["provenance_json"]), "facts": extra["facts"], "checks": extra["checks"],
                    "paths": extra["paths"]})
    return {"case_id": case_id, "run_id": run["id"], "run_status": run["status"],
            "dataset_version": run["dataset_version"], "findings": out}


@router.post("/{case_id}/evidence", response_model=EvidenceOut)
def evidence(case_id: int, body: EvidenceIn, user=Depends(current_user), conn=Depends(conn_dep),
             renv=Depends(run_env_dep), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    case = records.get_case(conn, case_id, user["id"])
    status, payload, replayed = run_idempotent(
        conn, user["id"], f"cases.{case_id}.evidence", idempotency_key, body.model_dump(),
        lambda: (200, run_service.release_evidence(conn, renv, case, body.fixture_id, body.expected_version)))
    return _json(status, payload, replayed)


@router.post("/{case_id}/review", response_model=ReviewOut)
def review(case_id: int, body: ReviewIn, user=Depends(current_user), conn=Depends(conn_dep),
           idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    case = records.get_case(conn, case_id, user["id"])
    status, payload, replayed = run_idempotent(
        conn, user["id"], f"cases.{case_id}.review", idempotency_key, body.model_dump(),
        lambda: (200, run_service.review(conn, case, user["id"], body.run_id, body.decision, body.note)))
    return _json(status, payload, replayed)


@router.get("/{case_id}/report")
def report(case_id: int, run_id: str | None = Query(default=None), format: Literal["json", "html"] = "json",
           user=Depends(current_user), conn=Depends(conn_dep)):
    case = records.get_case(conn, case_id, user["id"])
    run = _resolve_run(conn, case, run_id)
    rep = conn.execute("SELECT * FROM reports WHERE run_id=?", (run["id"],)).fetchone()
    if rep is None:
        raise AppError(404, "NO_REPORT", "This run has no verified report", {"run_status": run["status"],
                                                                             "error_code": run["error_code"]})
    headers = {"X-Report-SHA256": rep["sha256"], "Cache-Control": "no-store",
               "Content-Disposition": f'inline; filename="fomo-case{case_id}-{run["id"]}.{format}"'}
    if format == "html":
        return Response(rep["html_snapshot"], media_type="text/html; charset=utf-8",
                        headers=headers | {"Content-Security-Policy": reports.HTML_CSP})
    return Response(rep["json_snapshot"], media_type="application/json", headers=headers)


@router.get("/{case_id}/events")
def events(case_id: int, run_id: str | None = Query(default=None), after_seq: int = Query(default=0, ge=0),
           user=Depends(current_user), conn=Depends(conn_dep)):
    records.get_case(conn, case_id, user["id"])
    if run_id:
        run = _run(conn, case_id, run_id)
    else:
        run = conn.execute("SELECT * FROM runs WHERE case_id=? ORDER BY created_at DESC LIMIT 1", (case_id,)).fetchone()
        if run is None:
            return {"case_id": case_id, "run_id": None, "run_status": None, "events": [], "next_seq": after_seq}
    rows = conn.execute("SELECT seq, type, agent, tool, decision, record_ids_json, outcome, rationale, created_at "
                        "FROM events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 500", (run["id"], after_seq)).fetchall()
    evs = [{**{k: r[k] for k in r.keys() if k != "record_ids_json"}, "record_ids": json.loads(r["record_ids_json"])}
           for r in rows]
    status = conn.execute("SELECT status FROM runs WHERE id=?", (run["id"],)).fetchone()["status"]
    return {"case_id": case_id, "run_id": run["id"], "run_status": status, "events": evs,
            "next_seq": evs[-1]["seq"] if evs else after_seq}


@router.get("/{case_id}/runs/{run_id}/passports")
def run_passports(case_id: int, run_id: str, user=Depends(current_user), conn=Depends(conn_dep), penv=Depends(penv_dep)):
    records.get_case(conn, case_id, user["id"])
    _run(conn, case_id, run_id)
    snaps = []
    for r in conn.execute("SELECT * FROM run_passports WHERE run_id=? ORDER BY agent_id", (run_id,)):
        v = registry.verify(conn, penv, r["jws"])
        snaps.append({"agent_id": r["agent_id"], "passport_id": r["passport_id"], "revision": r["revision"],
                      "pinned_at": r["pinned_at"], "claims": json.loads(r["claims_json"]),
                      "historical_signature_valid": v["signature_valid"],
                      "current_eligibility": {k: v[k] for k in ("authorized", "status", "reason_code", "checked_at")}})
    stamps = [{**{k: s[k] for k in s.keys() if k != "record_ids_json"}, "record_ids": json.loads(s["record_ids_json"])}
              for s in conn.execute("SELECT seq, agent_id, passport_id, revision, capability, tool, decision, reason_code, "
                                    "record_ids_json, duration_ms, created_at FROM passport_stamps WHERE run_id=? ORDER BY seq",
                                    (run_id,))]
    return {"case_id": case_id, "run_id": run_id, "passports": snaps, "stamps": stamps}
