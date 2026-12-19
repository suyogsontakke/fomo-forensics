"""Light (KT-LIGHT-002): test competing legitimate explanations; record support, counterevidence or untested status."""
from __future__ import annotations

from typing import Any

from ..services import patterns
from .runtime import Runtime

AGENT = "light"


def _alt(aid: str, claim: str, status: str, supporting: list[str], rationale: str, distinguishing: str,
         contradicting: list[str] | None = None) -> dict[str, Any]:
    return {"alternative_id": aid, "claim": claim, "status": status, "record_ids": supporting,
            "supporting_ids": supporting, "contradicting_ids": contradicting or [], "rationale": rationale,
            "distinguishing_evidence": distinguishing}


def run(state: dict[str, Any], rt: Runtime) -> dict[str, Any]:
    rt.emit("agent.started", agent=AGENT, rationale="Challenge each candidate with legitimate explanations")
    cands = rt.staged(AGENT, "candidates.read", "read_candidates", state.get("candidates") or [],
                      sorted({i for c in state.get("candidates") or [] for i in c["record_ids"]}))
    if not cands:
        rt.staged(AGENT, "alternatives.write", "emit_alternatives", {}, [])
        rt.emit("alternative.emitted", agent=AGENT, outcome="none", rationale="No candidates to challenge")
        return {"alternatives": {}}
    context = rt.context_records(AGENT)
    history = rt.wallet_history(AGENT)
    w, v = rt.scope.wallet, rt.scope.dataset_version
    processor = [r["record_id"] for r in context if r["category"] == "payment_processor"]
    gaps = [r for r in context if r["kind"] == "coverage_gap"]
    recurring = patterns.recurring_receipts([t for t in history if t["tx_id"] not in
                                             {i for c in cands for i in c["record_ids"]}], w)
    out: dict[str, list[dict]] = {}
    for c in cands:
        alts: list[dict] = []
        if c["kind"] in ("fan_in", "fan_in_then_outflow"):
            if processor:
                alts.append(_alt("A1", "Routine payment processing", "plausible", processor,
                                 f"{', '.join(processor)} states that {w} routinely processes customer payments; several "
                                 f"customer receipts followed by a settlement payment is consistent with that activity. "
                                 f"It does not establish the purpose of any specific transfer.",
                                 "Settlement or processor records linking the outgoing transfer to customer orders."))
            else:
                alts.append(_alt("A1", "Routine payment processing", "untested", [],
                                 f"No record in dataset version {v} describes {w}'s business activity.",
                                 f"A merchant registry entry or processor agreement for {w}."))
            if recurring:
                alts.append(_alt("A2", "Established recurring receipts", "plausible", recurring["sample_ids"],
                                 f"{w} received {recurring['receipts']} other transfers from {recurring['senders']} "
                                 f"senders over {recurring['days']} days in the available records.",
                                 "Invoices or order records for the receipts."))
        elif c["kind"] == "outflow_exceeds_observed_inflow":
            if gaps:
                ids = [g["record_id"] for g in gaps]
                alts.append(_alt("A1", "Balance held from before the archive coverage window", "plausible", ids,
                                 f"{', '.join(ids)} documents missing coverage for {w}; earlier inflows may exist "
                                 f"outside the available records.",
                                 f"Archive records for {w} before the documented coverage start."))
            else:
                alts.append(_alt("A1", "Balance held from earlier activity", "untested", [],
                                 f"No coverage information for {w} in dataset version {v}.",
                                 f"Complete transaction history for {w}."))
        elif c["kind"] == "parallel_transfers":
            alts.append(_alt("A1", "Separate legitimate payments recorded at the same time", "untested", [],
                             "Identical fields do not show whether these are repeats, splits or independent payments.",
                             "Source-system receipts showing distinct payment references."))
        out[c["candidate_id"]] = alts
    ids = sorted({i for alts in out.values() for a in alts for i in a["record_ids"]})
    rt.staged(AGENT, "alternatives.write", "emit_alternatives", out, ids)
    for cid, alts in out.items():
        for a in alts:
            rt.emit("alternative.emitted", agent=AGENT, record_ids=a["record_ids"], outcome=a["status"],
                    rationale=f"{cid}/{a['alternative_id']} {a['claim']}: {a['status']}")
    return {"alternatives": out}
