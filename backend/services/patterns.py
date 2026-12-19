"""Pattern tools (pandas). Thresholds are documented in docs/DECISIONS.md.

Patterns describe observable record structure only. None of them implies ownership,
coordination, guilt or that the same funds moved onward."""
from __future__ import annotations

from typing import Any

import pandas as pd

FAN_IN_MIN = 3                 # inbound transfers from distinct senders
FAN_IN_SPAN_MINUTES = 60       # all inside this span
SIMILAR_TOLERANCE = 0.02       # each amount within +/-2% of the group median
OUTFLOW_FOLLOW_HOURS = 24      # an outbound transfer after the last inbound, inside this horizon and the scope
RECURRING_MIN_RECEIPTS = 10    # established receipts: count, distinct senders, distinct days
RECURRING_MIN_SENDERS = 5
RECURRING_MIN_DAYS = 3


def _frame(transfers: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(transfers, columns=["tx_id", "from_wallet", "to_wallet", "amount_minor", "timestamp_utc"])
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["timestamp_utc"], utc=True, format="%Y-%m-%dT%H:%M:%SZ")
    return df.sort_values(["ts", "tx_id"]).reset_index(drop=True)


def fan_in_groups(transfers: list[dict[str, Any]], wallet: str) -> list[list[str]]:
    """Greedy, non-overlapping groups of near-equal inbound transfers from distinct senders."""
    df = _frame(transfers)
    if df.empty:
        return []
    inbound = df[df["to_wallet"] == wallet].reset_index(drop=True)
    groups, used = [], set()
    for i in range(len(inbound)):
        if inbound.at[i, "tx_id"] in used:
            continue
        span_end = inbound.at[i, "ts"] + pd.Timedelta(minutes=FAN_IN_SPAN_MINUTES)
        win = inbound[(inbound["ts"] >= inbound.at[i, "ts"]) & (inbound["ts"] <= span_end)
                      & (~inbound["tx_id"].isin(used))]
        median = win["amount_minor"].median()
        similar = win[(win["amount_minor"] - median).abs() <= SIMILAR_TOLERANCE * median]
        similar = similar.drop_duplicates("from_wallet")
        if len(similar) >= FAN_IN_MIN:
            ids = similar["tx_id"].tolist()
            groups.append(ids)
            used.update(ids)
    return groups


def outflows_after(transfers: list[dict[str, Any]], wallet: str, after_utc: str, end_utc: str) -> list[str]:
    df = _frame(transfers)
    if df.empty:
        return []
    after = pd.Timestamp(after_utc)
    horizon = min(after + pd.Timedelta(hours=OUTFLOW_FOLLOW_HOURS), pd.Timestamp(end_utc))
    out = df[(df["from_wallet"] == wallet) & (df["ts"] > after) & (df["ts"] <= horizon)]
    return out["tx_id"].tolist()


def parallel_groups(transfers: list[dict[str, Any]]) -> list[list[str]]:
    """Distinct tx IDs with identical sender, receiver, amount and time: preserved as separate records."""
    df = _frame(transfers)
    if df.empty:
        return []
    grouped = df.groupby(["from_wallet", "to_wallet", "amount_minor", "timestamp_utc"])["tx_id"].apply(list)
    return sorted([sorted(ids) for ids in grouped if len(ids) > 1])


def flow_totals(transfers: list[dict[str, Any]], wallet: str) -> dict[str, Any]:
    df = _frame(transfers)
    if df.empty:
        return {"inbound_ids": [], "outbound_ids": [], "inbound_minor": 0, "outbound_minor": 0}
    inn, out = df[df["to_wallet"] == wallet], df[df["from_wallet"] == wallet]
    return {"inbound_ids": inn["tx_id"].tolist(), "outbound_ids": out["tx_id"].tolist(),
            "inbound_minor": int(inn["amount_minor"].sum()), "outbound_minor": int(out["amount_minor"].sum())}


def recurring_receipts(history: list[dict[str, Any]], wallet: str) -> dict[str, Any] | None:
    """Evidence of established receiving activity (a legitimate-explanation signal), or None."""
    df = _frame(history)
    if df.empty:
        return None
    inn = df[df["to_wallet"] == wallet]
    days = inn["ts"].dt.strftime("%Y-%m-%d").nunique()
    senders = inn["from_wallet"].nunique()
    if len(inn) >= RECURRING_MIN_RECEIPTS and senders >= RECURRING_MIN_SENDERS and days >= RECURRING_MIN_DAYS:
        return {"receipts": int(len(inn)), "senders": int(senders), "days": int(days),
                "sample_ids": inn["tx_id"].head(10).tolist()}
    return None
