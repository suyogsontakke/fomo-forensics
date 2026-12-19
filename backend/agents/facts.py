"""Deterministic facts and claim wording, shared by L (to propose) and Near (to recompute independently).

Claims state observable record structure only: counts, amounts, times, direction. They never assert
that funds are the same, that wallets share an owner, coordination, guilt or innocence."""
from __future__ import annotations

from typing import Any

from ..services.records import format_amount


def _hhmm(ts: str) -> str:
    return ts[11:16]


def _brief(t: dict[str, Any]) -> dict[str, Any]:
    return {"tx_id": t["tx_id"], "from_wallet": t["from_wallet"], "to_wallet": t["to_wallet"],
            "amount_minor": t["amount_minor"], "timestamp_utc": t["timestamp_utc"]}


def compute_facts(kind: str, records: list[dict[str, Any]], wallet: str, inbound_ids: list[str],
                  outbound_ids: list[str]) -> dict[str, Any]:
    by_id = {r["record_id"]: r for r in records if r.get("record_type") == "transfer"}
    inbound = [by_id[i] for i in inbound_ids if i in by_id]
    outbound = [by_id[i] for i in outbound_ids if i in by_id]
    inbound.sort(key=lambda t: (t["timestamp_utc"], t["tx_id"]))
    outbound.sort(key=lambda t: (t["timestamp_utc"], t["tx_id"]))
    return {
        "kind": kind, "wallet": wallet,
        "inbound": [_brief(t) for t in inbound], "outbound": [_brief(t) for t in outbound],
        "inbound_count": len(inbound), "outbound_count": len(outbound),
        "inbound_total_minor": sum(t["amount_minor"] for t in inbound),
        "outbound_total_minor": sum(t["amount_minor"] for t in outbound),
        "directions_ok": all(t["to_wallet"] == wallet for t in inbound) and all(t["from_wallet"] == wallet for t in outbound),
    }


def claim_text(f: dict[str, Any]) -> str:
    w = f["wallet"]
    if f["kind"] in ("fan_in", "fan_in_then_outflow"):
        first, last = f["inbound"][0]["timestamp_utc"], f["inbound"][-1]["timestamp_utc"]
        text = (f"{f['inbound_count']} transfers into {w} totalling {format_amount(f['inbound_total_minor'])} "
                f"between {_hhmm(first)} and {_hhmm(last)} UTC on {first[:10]}")
        if f["outbound"]:
            outs = "; ".join(f"{format_amount(o['amount_minor'])} from {w} to {o['to_wallet']} at "
                             f"{_hhmm(o['timestamp_utc'])} UTC" for o in f["outbound"])
            text += f"; later: {outs}"
        return text + "."
    if f["kind"] == "outflow_exceeds_observed_inflow":
        return (f"{w} sent {format_amount(f['outbound_total_minor'])} in {f['outbound_count']} transfer(s) while "
                f"{format_amount(f['inbound_total_minor'])} of inflow in {f['inbound_count']} transfer(s) appears in "
                f"the available records for the selected window.")
    if f["kind"] == "parallel_transfers":
        t = f["inbound"][0] if f["inbound"] else f["outbound"][0]
        return (f"{f['inbound_count'] + f['outbound_count']} separate transfers with identical sender "
                f"({t['from_wallet']}), receiver ({t['to_wallet']}), amount ({format_amount(t['amount_minor'])}) and "
                f"time ({t['timestamp_utc']}) are recorded under distinct IDs.")
    raise ValueError(f"unknown candidate kind {f['kind']}")
