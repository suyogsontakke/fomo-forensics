"""Page 3: fixture determinism and validation, graph bounds (exact limit and one above), ties, parallel edges."""
from __future__ import annotations

import pytest

from backend.fixtures.generator import SCENARIOS, FixtureError, canonical, fixture_sha256, generate, validate
from backend.services import graph, patterns


def _t(i, a, b, minute, amount=100):
    return {"tx_id": f"X{i:03d}", "from_wallet": a, "to_wallet": b, "amount_minor": amount, "unit": "TXU",
            "timestamp_utc": f"2026-03-14T{10 + minute // 60:02d}:{minute % 60:02d}:00Z"}


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_fixtures_deterministic_and_sized(scenario):
    a, b = generate(scenario, 42), generate(scenario, 42)
    assert canonical(a) == canonical(b) and fixture_sha256(a) != fixture_sha256(generate(scenario, 43))
    assert 100 <= len(a["transactions"]) <= 300
    assert all(isinstance(t["amount_minor"], int) for t in a["transactions"])


def test_checked_in_fixtures_match_generator():
    from pathlib import Path
    for s in SCENARIOS:
        p = Path("backend/fixtures") / f"{s}.json"
        assert p.read_text(encoding="utf-8") == canonical(generate(s, 42))


def test_hub_core_sequence_exact():
    fx = generate("shared_payment_hub", 42)
    by = {t["tx_id"]: t for t in fx["transactions"]}
    assert [(by[i]["from_wallet"], by[i]["to_wallet"], by[i]["amount_minor"], by[i]["timestamp_utc"]) for i in
            ("T01", "T02", "T03", "T04")] == [
        ("W-A", "W-H", 10000, "2026-03-14T13:00:00Z"), ("W-B", "W-H", 10100, "2026-03-14T13:05:00Z"),
        ("W-C", "W-H", 9900, "2026-03-14T13:09:00Z"), ("W-H", "W-Z", 25000, "2026-03-14T14:00:00Z")]
    assert "R05" not in by and fx["releasable"][0]["record_id"] == "R05"
    assert not any("W-H" in (t["from_wallet"], t["to_wallet"]) for t in fx["transactions"]
                   if t["tx_id"] not in ("T01", "T02", "T03", "T04"))


@pytest.mark.parametrize("mutate,msg", [
    (lambda t: t.update(amount_minor=1.5), "positive integer"), (lambda t: t.update(amount_minor=0), "positive integer"),
    (lambda t: t.update(to_wallet=t["from_wallet"]), "self-transfer"), (lambda t: t.update(timestamp_utc="14/03/2026"), "UTC"),
    (lambda t: t.pop("unit"), "missing unit")])
def test_malformed_records_rejected(mutate, msg):
    fx = generate("shared_payment_hub", 42)
    mutate(fx["transactions"][0])
    with pytest.raises(FixtureError, match=msg):
        validate(fx)


def test_duplicate_ids_rejected_parallel_preserved():
    fx = generate("shared_payment_hub", 42)
    fx["transactions"].append(dict(fx["transactions"][0]))
    with pytest.raises(FixtureError, match="duplicate"):
        validate(fx)
    txs = generate("shared_payment_hub", 42)["transactions"]
    g = graph.build_graph(txs)
    assert g.has_edge("W-07", "W-08", key="T900") and g.has_edge("W-07", "W-08", key="T901")
    assert ["T900", "T901"] in patterns.parallel_groups(txs)


def test_hop_limit_exact_and_above():
    chain3 = [_t(1, "A", "B", 0), _t(2, "B", "C", 1), _t(3, "C", "D", 2)]
    assert graph.trace_paths(chain3, "A", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")["paths"] == [["X001", "X002", "X003"]]
    chain4 = chain3 + [_t(4, "D", "E", 3)]
    paths = graph.trace_paths(chain4, "A", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")["paths"]
    assert max(len(p) for p in paths) == 3 and ["X001", "X002", "X003", "X004"] not in paths


def test_path_limit_exact_and_above():
    exact = [_t(i, f"S{i}", "H", i) for i in range(1, 101)] + [_t(500, "H", "Z", 300)]
    r = graph.trace_paths(exact, "H", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    assert len(r["paths"]) == 100 and r["truncated"] is False
    above = [_t(i, f"S{i}", "H", i) for i in range(1, 102)] + [_t(500, "H", "Z", 300)]
    r = graph.trace_paths(above, "H", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    assert len(r["paths"]) == 100 and r["truncated"] is True


def test_window_limit_exact_and_above():
    graph.validate_window("2026-03-14T00:00:00Z", "2026-03-21T00:00:00Z")
    with pytest.raises(ValueError):
        graph.validate_window("2026-03-14T00:00:00Z", "2026-03-21T00:00:01Z")
    with pytest.raises(ValueError):
        graph.validate_window("2026-03-14T00:00:00Z", "2026-03-14T00:00:00Z")


def test_strictly_increasing_and_ties_ambiguous():
    txs = [_t(1, "A", "B", 0), _t(2, "B", "C", 0), _t(3, "B", "D", 5)]
    r = graph.trace_paths(txs, "B", "2026-03-14T00:00:00Z", "2026-03-14T23:00:00Z")
    assert r["paths"] == [["X001", "X003"]] and r["ambiguous_ties"] == [["X001", "X002"]]


def test_hub_paths_stable_and_bounded():
    txs = generate("shared_payment_hub", 42)["transactions"]
    a = graph.trace_paths(txs, "W-H", "2026-03-14T12:00:00Z", "2026-03-14T18:00:00Z")
    b = graph.trace_paths(list(reversed(txs)), "W-H", "2026-03-14T12:00:00Z", "2026-03-14T18:00:00Z")
    assert a["paths"] == b["paths"] and ["T01", "T04", "T05"] in a["paths"]


def test_fan_in_thresholds_follow_records():
    base = [_t(1, "A", "H", 0, 10000), _t(2, "B", "H", 5, 10100), _t(3, "C", "H", 9, 9900)]
    assert patterns.fan_in_groups(base, "H") == [["X001", "X002", "X003"]]
    off = [_t(1, "A", "H", 0, 10000), _t(2, "B", "H", 5, 10500), _t(3, "C", "H", 9, 9900)]
    assert patterns.fan_in_groups(off, "H") == []  # 5% away from the median is not "similar"
    late = [_t(1, "A", "H", 0, 10000), _t(2, "B", "H", 5, 10100), _t(3, "C", "H", 61, 9900)]
    assert patterns.fan_in_groups(late, "H") == []  # outside the 60-minute span
