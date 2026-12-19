"""L (KT-L-001): select tracing and pattern tools, propose candidates with source IDs."""
from __future__ import annotations

from typing import Any

from .facts import claim_text, compute_facts
from .runtime import Runtime

AGENT = "l"


def run(state: dict[str, Any], rt: Runtime) -> dict[str, Any]:
    attempt = state.get("retry_count", 0)
    targets = set(state.get("retry_targets") or [])
    rt.emit("agent.started", agent=AGENT, outcome="retry" if targets else "start",
            rationale=(f"Retry {attempt}: recomputing {', '.join(sorted(targets))}" if targets
                       else "Trace transfers in the selected wallet and window"))
    scoped = rt.scope_transfers(AGENT)
    window = rt.window_transfers(AGENT)
    traced = rt.trace_paths(AGENT, window)
    pats = rt.compute_patterns(AGENT, scoped)
    by_id = {t["tx_id"]: t | {"record_id": t["tx_id"], "record_type": "transfer"} for t in scoped}
    wallet = rt.scope.wallet

    proposals: list[tuple[str, list[str], list[str]]] = []
    for f in pats["fan_in"]:
        kind = "fan_in_then_outflow" if f["outbound_ids"] else "fan_in"
        proposals.append((kind, f["inbound_ids"], f["outbound_ids"]))
    tot = pats["totals"]
    if tot["outbound_ids"] and tot["outbound_minor"] > tot["inbound_minor"]:
        proposals.append(("outflow_exceeds_observed_inflow", tot["inbound_ids"], tot["outbound_ids"]))
    for group in pats["parallel"]:
        inn = [i for i in group if by_id[i]["to_wallet"] == wallet]
        out = [i for i in group if by_id[i]["from_wallet"] == wallet]
        proposals.append(("parallel_transfers", inn, out))

    previous = {c["candidate_id"]: c for c in state.get("candidates") or []}
    candidates = []
    for n, (kind, inn, out) in enumerate(proposals, start=1):
        cid = f"C-{n:02d}"
        if targets and cid not in targets and cid in previous:
            candidates.append(previous[cid])  # untouched by a targeted retry
            continue
        facts = compute_facts(kind, list(by_id.values()), wallet, inn, out)
        if rt.options.get("corrupt_attempts", 0) > attempt and n == 1:
            # Test-only fault injection: a wrong total that Near must catch.
            facts = dict(facts, inbound_total_minor=facts["inbound_total_minor"] + 100)
        ids = [t["tx_id"] for t in facts["inbound"] + facts["outbound"]]
        related_paths = [p for p in traced["paths"] if set(p) & set(ids)]
        candidates.append({"candidate_id": cid, "kind": kind, "claim": claim_text(facts), "record_ids": ids,
                           "facts": facts, "paths": related_paths[:20], "attempt": attempt})
    all_ids = sorted({i for c in candidates for i in c["record_ids"]})
    rt.staged(AGENT, "candidates.write", "emit_candidates", candidates, all_ids)
    for c in candidates:
        rt.emit("candidate.emitted", agent=AGENT, record_ids=c["record_ids"], outcome=c["kind"],
                rationale=f"{c['candidate_id']}: {c['claim']}")
    if not candidates:
        rt.emit("candidate.emitted", agent=AGENT, outcome="none",
                rationale=f"No review-worthy pattern among {len(scoped)} scoped transfers")
    return {"candidates": candidates, "retry_targets": [],
            "trace": {"paths": traced["paths"], "truncated": traced["truncated"],
                      "ambiguous_ties": traced["ambiguous_ties"], "limits": traced["limits"],
                      "scoped_ids": [t["tx_id"] for t in scoped],
                      "inbound_minor": tot["inbound_minor"], "outbound_minor": tot["outbound_minor"],
                      "inbound_count": len(tot["inbound_ids"]), "outbound_count": len(tot["outbound_ids"])}}
