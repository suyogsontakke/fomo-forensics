"""Matched benchmark (PRD page 8): baseline (L + basic archive) vs full four-role task force.

Same fixtures, gate, tools, hardware and time limit; no LLM; fresh isolated workspace per trial; serial trials;
alternating order. Every metric is computed from recorded observations. Definitions:
- completion: both the v1 run and the post-R05 v2 run reach status 'completed'. Denominator: trials.
- latency: wall time from run submission to terminal status, per run (v1 and v2). Percentile: nearest-rank.
- citation accuracy: findings whose cited IDs all exist in the pinned version AND whose claim equals the claim
  recomputed from those records / all findings produced.
- alternatives coverage: findings with >= 1 alternative / all findings.
- revision pass: after releasing R05, a v2 finding cites R05 in a 'plausible' alternative while keeping T01-T04, and
  the v1 report is byte-identical. Denominator: trials.
- gate: checks, denials and gate time from the gate's own counters."""
from __future__ import annotations

import json
import math
import os
import platform
import statistics
import sys
import time
from importlib.metadata import version as pkg_version
from typing import Any

from ..agents.facts import claim_text, compute_facts
from ..config import ENGINE_REVISION
from ..passports import PassportEnv
from . import records, run_service
from .evaluation import HUB
from .workspace import Workspace

MODES = ("baseline", "full")


def _p(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    k = max(1, math.ceil(q * len(s)))
    return round(s[k - 1], 2)


def _timed_run(ws: Workspace, mode: str, case, release: bool = False) -> tuple[dict, float, dict]:
    renv = ws.renv(mode=mode)
    t0 = time.perf_counter()
    c = ws.refresh(case)
    if release:
        out = run_service.release_evidence(ws.conn, renv, c, "R05", c["current_version"])
        run_id = out["run_id"]
    else:
        run_id = run_service.start_investigation(ws.conn, renv, c, *HUB, c["current_version"])["run_id"]
    run_service.wait(run_id)
    ms = (time.perf_counter() - t0) * 1000
    gate = renv.options.get("_last", {}).get(run_id, {}).get("gate", {"checks": 0, "denials": 0, "gate_ms": 0.0})
    return run_service.run_summary(ws.conn, run_id), ms, gate


def _findings(ws: Workspace, run_id: str) -> list[dict]:
    row = ws.conn.execute("SELECT json_snapshot FROM reports WHERE run_id=?", (run_id,)).fetchone()
    return json.loads(row[0])["findings"] if row else []


def _citation_ok(ws: Workspace, case_id: int, f: dict) -> bool:
    recs, missing = records.lookup(ws.conn, case_id, f["dataset_version"], f["record_ids"])
    fx = f["facts"]
    re_ = compute_facts(fx["kind"], recs, fx["wallet"], [t["tx_id"] for t in fx["inbound"]], [t["tx_id"] for t in fx["outbound"]])
    return not missing and claim_text(re_) == f["claim"]


def trial(base: PassportEnv, mode: str, seed: int, timeout_s: float) -> dict[str, Any]:
    with Workspace(base, timeout_s) as ws:
        case = ws.case("shared_payment_hub", seed)
        r1, ms1, g1 = _timed_run(ws, mode, case)
        v1_before = ws.conn.execute("SELECT json_snapshot FROM reports WHERE run_id=?", (r1["run_id"],)).fetchone()
        r2, ms2, g2 = _timed_run(ws, mode, case, release=True) if r1["status"] == "completed" else (None, None, None)
        v1_after = ws.conn.execute("SELECT json_snapshot FROM reports WHERE run_id=?", (r1["run_id"],)).fetchone()
        f1 = _findings(ws, r1["run_id"])
        f2 = _findings(ws, r2["run_id"]) if r2 else []
        all_f = f1 + f2
        revision = bool(r2 and r2["status"] == "completed" and v1_before and v1_after and v1_before[0] == v1_after[0]
                        and any("R05" in a["record_ids"] and a["status"] == "plausible" and
                                {"T01", "T02", "T03", "T04"} <= set(f["record_ids"]) for f in f2 for a in f["alternatives"]))
        return {"mode": mode, "seed": seed,
                "completed": r1["status"] == "completed" and bool(r2) and r2["status"] == "completed",
                "latency_ms": [round(x, 2) for x in (ms1, ms2) if x is not None],
                "runs": [{"run_id": r["run_id"], "status": r["status"], "error_code": r["error_code"]} for r in (r1, r2) if r],
                "findings": len(all_f), "citations_ok": sum(_citation_ok(ws, case["id"], f) for f in all_f),
                "with_alternatives": sum(1 for f in all_f if f["alternatives"]), "revision_pass": revision,
                "failures": sum(1 for r in (r1, r2) if r and r["status"] != "completed"),
                "gate_checks": sum(g["checks"] for g in (g1, g2) if g), "gate_denials": sum(g["denials"] for g in (g1, g2) if g),
                "gate_ms": round(sum(g["gate_ms"] for g in (g1, g2) if g), 3)}


def aggregate(obs: list[dict]) -> dict[str, Any]:
    out = {}
    for mode in MODES:
        rows = [o for o in obs if o["mode"] == mode]
        lat = [x for o in rows for x in o["latency_ms"]]
        nf = sum(o["findings"] for o in rows)
        out[mode] = {
            "trials": len(rows), "runs": sum(len(o["runs"]) for o in rows),
            "completion_rate": {"num": sum(o["completed"] for o in rows), "den": len(rows)},
            "latency_ms_median": round(statistics.median(lat), 2) if lat else None,
            "latency_ms_p95": _p(lat, 0.95), "latency_samples": len(lat),
            "citation_accuracy": {"num": sum(o["citations_ok"] for o in rows), "den": nf},
            "alternatives_coverage": {"num": sum(o["with_alternatives"] for o in rows), "den": nf},
            "revision_pass_rate": {"num": sum(o["revision_pass"] for o in rows), "den": len(rows)},
            "failures": sum(o["failures"] for o in rows),
            "gate_checks": sum(o["gate_checks"] for o in rows), "gate_denials": sum(o["gate_denials"] for o in rows),
            "gate_ms_total": round(sum(o["gate_ms"] for o in rows), 2),
        }
    return out


def environment() -> dict[str, Any]:
    def v(p: str) -> str:
        try:
            return pkg_version(p)
        except Exception:
            return "unknown"
    return {"python": sys.version.split()[0], "platform": platform.platform(), "machine": platform.machine(),
            "cpu_count": os.cpu_count(), "engine_revision": ENGINE_REVISION,
            "langgraph": v("langgraph"), "networkx": v("networkx"), "pandas": v("pandas"), "llm": "none"}


def run_benchmark(base: PassportEnv, seeds: list[int], repetitions: int, timeout_s: float = 30.0) -> dict[str, Any]:
    obs = []
    trial_no = 0
    for seed in seeds:
        for rep in range(repetitions):
            order = MODES if trial_no % 2 == 0 else tuple(reversed(MODES))  # alternate order
            for mode in order:
                o = trial(base, mode, seed, timeout_s)
                o.update({"trial": trial_no + 1, "repetition": rep + 1, "order": list(order)})
                obs.append(o)
            trial_no += 1
    return {"suite": "cyber01_v2", "seeds": seeds, "repetitions": repetitions, "environment": environment(),
            "definitions": __doc__, "metrics": aggregate(obs), "observations": obs,
            "limitations": f"{trial_no} matched trial pair(s) on one machine; small samples, so percentiles are "
                           f"indicative only. Latency includes SQLite writes in a temporary workspace."}
