"""Near (KT-NEAR-003): independently recompute claims and citations, preserve unknowns, request targeted retries.

A failed factual check (missing/out-of-scope ID, wrong number, wrong direction) triggers a retry of L for that
candidate, at most twice. Missing context is NOT a failure: it becomes stated uncertainty."""
from __future__ import annotations

from typing import Any

from ..services.records import format_amount
from .facts import claim_text, compute_facts
from .runtime import Runtime

AGENT = "near"
MAX_RETRIES = 2


def _references_ok(alts: list[dict], recs: list[dict]) -> bool:
    kinds = {r["record_id"]: r.get("record_type") for r in recs}
    for a in alts:
        cited = a.get("reference_ids", [])
        if any(kinds.get(i) != "reference" for i in cited):
            return False  # every cited reference exists in the pinned version and is a reference
        if any(kinds.get(i) == "reference" for i in a.get("supporting_ids", [])):
            return False  # a public reference is never support
        if a["status"] == "plausible" and not a.get("supporting_ids"):
            return False  # plausible needs case evidence, never a reference alone
    return True


def _checks(c: dict, recs: list[dict], missing: list[str], rt: Runtime, alts: list[dict] | None = None) -> dict[str, bool]:
    s = rt.scope
    facts = c["facts"]
    recomputed = compute_facts(c["kind"], recs, s.wallet, [t["tx_id"] for t in facts["inbound"]],
                               [t["tx_id"] for t in facts["outbound"]])
    transfers = [r for r in recs if r.get("record_type") == "transfer"]
    in_scope = all(s.start_utc <= t["timestamp_utc"] <= s.end_utc and s.wallet in (t["from_wallet"], t["to_wallet"])
                   for t in transfers)
    numbers = all(recomputed[k] == facts[k] for k in ("inbound_count", "outbound_count", "inbound_total_minor",
                                                      "outbound_total_minor"))
    return {"citations_exist": not missing, "citations_in_scope": in_scope, "numbers_match": numbers,
            "directions_match": recomputed["directions_ok"],
            "claim_matches_records": numbers and claim_text(recomputed) == c["claim"],
            "references_valid": _references_ok(alts or [], recs)}


def _uncertainty(c: dict, alts: list[dict], context: list[dict], trace: dict, rt: Runtime) -> list[str]:
    s, f = rt.scope, c["facts"]
    u: list[str] = []
    if f["outbound"]:
        ids = ", ".join(o["tx_id"] for o in f["outbound"])
        u.append(f"Purpose of the outgoing transfer(s) {ids} is unknown.")
    u.append("The records show connectivity only; they do not show that the same funds moved onward, that the "
             "senders are related, or common control.")
    for a in alts:
        if a["status"] == "untested":
            u.append(f"Alternative '{a['claim']}' is untested: {a['rationale']}")
    for a in alts:
        for rid in a.get("reference_ids", []):
            u.append(f"{rid} is general public guidance retrieved with Olostep; it describes the pattern in general "
                     f"and establishes nothing about {s.wallet} or any transfer.")
    for g in (r for r in context if r["kind"] == "coverage_gap"):
        u.append(f"{g['record_id']}: {g['summary']}; earlier activity is unknown.")
    if f["kind"] == "outflow_exceeds_observed_inflow":
        diff = f["outbound_total_minor"] - f["inbound_total_minor"]
        u.append(f"The source of {format_amount(diff)} sent by {s.wallet} is not visible in the available records.")
    if trace.get("truncated"):
        u.append("Path search reached its limit; other paths may exist and are not excluded.")
    ids = set(c["record_ids"])
    for a, b in trace.get("ambiguous_ties", []):
        if a in ids or b in ids:
            u.append(f"{a} and {b} share a timestamp; their order is ambiguous.")
    return u


def run(state: dict[str, Any], rt: Runtime) -> dict[str, Any]:
    attempt = state.get("retry_count", 0)
    rt.emit("agent.started", agent=AGENT, rationale=f"Verify candidates (attempt {attempt + 1})")
    cand_ids = sorted({i for c in state.get("candidates") or [] for i in c["record_ids"]})
    cands = rt.staged(AGENT, "candidates.read", "read_candidates", state.get("candidates") or [], cand_ids)
    alts_by = rt.staged(AGENT, "alternatives.read", "read_alternatives", state.get("alternatives") or {},
                        sorted({i for alts in (state.get("alternatives") or {}).values() for a in alts for i in a["record_ids"]}))
    context = rt.context_records(AGENT) if cands else []
    failed: list[dict] = []
    verified: list[dict] = []
    for c in cands:
        alts = alts_by.get(c["candidate_id"], [])
        alt_ids = sorted({i for a in alts for i in a["record_ids"]})
        recs, missing = rt.fetch_records(AGENT, c["record_ids"] + [i for i in alt_ids if i not in c["record_ids"]])
        checks = _checks(c, recs, missing, rt, alts)
        bad = [k for k, ok in checks.items() if not ok]
        if bad:
            failed.append({"candidate_id": c["candidate_id"], "failed_checks": bad, "missing_ids": missing})
            rt.emit("verification.check", agent=AGENT, record_ids=c["record_ids"], decision="fail",
                    outcome=",".join(bad), rationale=f"{c['candidate_id']} failed: {', '.join(bad)}")
            continue
        rt.emit("verification.check", agent=AGENT, record_ids=c["record_ids"], decision="pass", outcome="all_checks",
                rationale=f"{c['candidate_id']}: citations exist, in scope; numbers, directions and claim recomputed")
        verified.append({"candidate": c, "alternatives": alts, "checks": checks,
                         "uncertainty": _uncertainty(c, alts, context, state.get("trace") or {}, rt)})

    if failed:
        if attempt < MAX_RETRIES:
            targets = [f["candidate_id"] for f in failed]
            rt.staged(AGENT, "retry.request", "request_retry", {"targets": targets, "failed": failed},
                      sorted({i for c in cands if c["candidate_id"] in targets for i in c["record_ids"]}))
            rt.emit("verification.retry", agent=AGENT, decision="retry", outcome=f"retry {attempt + 1}/{MAX_RETRIES}",
                    rationale=f"Unresolved checks sent back to L: {failed}")
            return {"retry_count": attempt + 1, "retry_targets": targets, "unresolved": failed}
        rt.emit("verification.failed", agent=AGENT, decision="fail", outcome="VERIFICATION_UNRESOLVED",
                rationale=f"Checks still failing after {MAX_RETRIES} retries: {failed}")
        return {"unresolved": failed, "error": {"code": "VERIFICATION_UNRESOLVED",
                                                "message": f"Verification unresolved after {MAX_RETRIES} retries"}}

    findings = []
    for n, v in enumerate(verified, start=1):
        c = v["candidate"]
        findings.append({"finding_id": f"F-{n:02d}", "dataset_version": rt.scope.dataset_version, "claim": c["claim"],
                         "record_ids": c["record_ids"], "alternatives": v["alternatives"], "uncertainty": v["uncertainty"],
                         "status": "supported_observation", "facts": c["facts"], "candidate_id": c["candidate_id"],
                         "checks": v["checks"], "paths": c["paths"]})
    rt.staged(AGENT, "findings.verify", "submit_verification", findings,
              sorted({i for f in findings for i in f["record_ids"]}))
    rt.emit("verification.passed", agent=AGENT, decision="pass", outcome=f"{len(findings)} finding(s) verified",
            rationale="All factual checks passed; unknowns preserved as uncertainty")
    return {"findings": findings, "unresolved": []}
