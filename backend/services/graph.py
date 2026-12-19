"""Transfer graph: networkx MultiDiGraph keyed by tx_id, bounded time-respecting path search.

Bounds (PRD page 3, enforced server-side for every run): at most 3 hops, at most 100 paths,
a 168-hour window, strictly increasing timestamps. Equal timestamps are never chained; they are
reported as ambiguous order. Paths describe record connectivity only: they never show that the
same funds moved, or common ownership."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import networkx as nx

MAX_HOPS = 3
MAX_PATHS = 100
WINDOW_HOURS = 168
EXPLORATION_BUDGET = 20000  # hard cap on search steps; exceeding it marks the result truncated
TS_FMT = "%Y-%m-%dT%H:%M:%SZ"


def parse_ts(s: str) -> datetime:
    return datetime.strptime(s, TS_FMT).replace(tzinfo=timezone.utc)


def build_graph(transfers: list[dict[str, Any]]) -> nx.MultiDiGraph:
    g = nx.MultiDiGraph()
    for t in transfers:
        g.add_edge(t["from_wallet"], t["to_wallet"], key=t["tx_id"], tx_id=t["tx_id"],
                   amount_minor=t["amount_minor"], timestamp_utc=t["timestamp_utc"])
    return g


def validate_window(start_utc: str, end_utc: str) -> None:
    start, end = parse_ts(start_utc), parse_ts(end_utc)
    if end <= start:
        raise ValueError("end_utc must be after start_utc")
    if end - start > timedelta(hours=WINDOW_HOURS):
        raise ValueError(f"window exceeds {WINDOW_HOURS} hours")


def trace_paths(transfers: list[dict[str, Any]], wallet: str, start_utc: str, end_utc: str,
                max_hops: int = MAX_HOPS, max_paths: int = MAX_PATHS) -> dict[str, Any]:
    """Maximal time-respecting paths (2..max_hops edges) inside [start, end] that touch `wallet`.

    Stable order: by first timestamp, then tx IDs. `truncated` is true when more paths exist than
    returned: a truncated search cannot support a claim that no other path exists."""
    validate_window(start_utc, end_utc)
    max_hops = min(max_hops, MAX_HOPS)
    max_paths = min(max_paths, MAX_PATHS)
    edges = sorted((t for t in transfers if start_utc <= t["timestamp_utc"] <= end_utc),
                   key=lambda t: (t["timestamp_utc"], t["tx_id"]))
    g = build_graph(edges)
    ts_of = {t["tx_id"]: t["timestamp_utc"] for t in edges}
    out_edges: dict[str, list[dict]] = {}
    for t in edges:
        out_edges.setdefault(t["from_wallet"], []).append(t)
    found: list[tuple[str, ...]] = []
    ties: set[tuple[str, str]] = set()
    budget = [EXPLORATION_BUDGET]

    def touches(path: list[dict]) -> bool:
        return any(e["from_wallet"] == wallet or e["to_wallet"] == wallet for e in path)

    def extend(path: list[dict]) -> None:
        budget[0] -= 1
        if budget[0] < 0:
            return
        last = path[-1]
        nxt = []
        for e in out_edges.get(last["to_wallet"], []):
            if e["timestamp_utc"] > last["timestamp_utc"]:
                nxt.append(e)
            elif e["timestamp_utc"] == last["timestamp_utc"] and e["tx_id"] != last["tx_id"]:
                ties.add((last["tx_id"], e["tx_id"]))  # equal times: order unknown, never chained
        if not nxt or len(path) == max_hops:
            if len(path) >= 2 and touches(path):
                found.append(tuple(e["tx_id"] for e in path))
            return
        for e in nxt:
            extend(path + [e])

    for e in edges:
        extend([e])
    # Keep maximal paths only: drop any path that is a proper suffix of another found path.
    suffixes = {p[i:] for p in found for i in range(1, len(p))}
    unique = sorted({p for p in found if p not in suffixes}, key=lambda p: ([*map(ts_of.get, p)], p))
    truncated = len(unique) > max_paths or budget[0] < 0
    paths = [list(p) for p in unique[:max_paths]]
    involved = {w for w in g.nodes}
    return {"paths": paths, "truncated": truncated, "ambiguous_ties": sorted([list(t) for t in ties]),
            "limits": {"max_hops": max_hops, "max_paths": max_paths, "window_hours": WINDOW_HOURS},
            "edge_count": len(edges), "wallet_count": len(involved)}


def graph_payload(transfers: list[dict[str, Any]], labels: dict[str, str]) -> dict[str, Any]:
    g = build_graph(transfers)
    nodes = [{"id": n, "label": labels.get(n, n), "in_count": g.in_degree(n), "out_count": g.out_degree(n)}
             for n in sorted(g.nodes)]
    edges = [{"id": t["tx_id"], "source": t["from_wallet"], "target": t["to_wallet"], "amount_minor": t["amount_minor"],
              "unit": t["unit"], "timestamp_utc": t["timestamp_utc"],
              "parallel_index": 0} for t in sorted(transfers, key=lambda t: (t["timestamp_utc"], t["tx_id"]))]
    seen: dict[tuple[str, str], int] = {}
    for e in edges:
        k = (e["source"], e["target"])
        e["parallel_index"] = seen.get(k, 0)
        seen[k] = e["parallel_index"] + 1
    return {"nodes": nodes, "edges": edges}
