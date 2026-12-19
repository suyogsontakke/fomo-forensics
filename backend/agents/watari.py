"""Watari (KT-WATARI-004): archive verified findings, report, provenance and audit atomically.

No capability to edit source records or to record review decisions."""
from __future__ import annotations

from typing import Any

from .runtime import Runtime

AGENT = "watari"
ROLE_ACTIONS = {"l": "traced transfers and proposed the candidate", "light": "tested legitimate alternatives",
                "near": "recomputed facts and verified citations", "watari": "archived the verified report"}


def provenance(rt: Runtime, agents: list[str]) -> list[dict[str, Any]]:
    return [{"agent": a, "passport_id": rt.pinned[a]["passport_id"], "revision": rt.pinned[a]["revision"],
             "action": ROLE_ACTIONS[a]} for a in agents]


def run(state: dict[str, Any], rt: Runtime, baseline: bool = False) -> dict[str, Any]:
    rt.emit("agent.started", agent=AGENT, rationale="Archive verified output" if not baseline
            else "Baseline archive of unverified candidates")
    if baseline:
        source = [{"finding_id": f"F-{n:02d}", "dataset_version": rt.scope.dataset_version, "claim": c["claim"],
                   "record_ids": c["record_ids"], "alternatives": [], "uncertainty": [], "status": "unverified",
                   "facts": c["facts"], "candidate_id": c["candidate_id"], "checks": {}, "paths": c["paths"]}
                  for n, c in enumerate(state.get("candidates") or [], start=1)]
        agents = ["l", "watari"]
    else:
        source = state.get("findings") or []
        agents = ["l", "light", "near", "watari"]
    ids = sorted({i for f in source for i in f["record_ids"]})
    findings = rt.staged(AGENT, "findings.read", "read_verified", source, ids)
    findings = [dict(f, provenance=provenance(rt, agents)) for f in findings]
    audit = {"findings": [f["finding_id"] for f in findings], "record_ids": ids, "retry_count": state.get("retry_count", 0),
             "mode": "baseline" if baseline else "full"}
    rt.staged(AGENT, "audit.append", "append_audit", audit, ids)
    rt.gate.call(AGENT, "reports.write", "write_report",
                 lambda: rt.commit(findings=findings, trace=state.get("trace") or {}, mode=audit["mode"],
                                   retry_count=audit["retry_count"]),
                 record_ids=lambda _: ids)
    return {"findings": findings, "committed": True}
