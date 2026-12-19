"""Trusted runtime handed to agent nodes: the gate, the pinned scope and persistence callbacks.

Agents never receive a database handle. Each tool below is a bounded function executed only through
Gate.call with the calling agent's identity and one capability."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from ..passports.gate import Gate
from ..services import graph, patterns, records


@dataclass
class Scope:
    case_id: int
    run_id: str
    dataset_version: int
    wallet: str
    start_utc: str
    end_utc: str


@dataclass
class Runtime:
    gate: Gate
    scope: Scope
    emit: Callable[..., None]
    commit: Callable[..., None]
    pinned: dict[str, dict]                      # agent_id -> {passport_id, revision}
    options: dict[str, Any] = field(default_factory=dict)  # test-only fault injection; never from the API

    # ---- tools (each one = one capability) ----
    def _conn(self):
        return self.gate.ctx.conn

    def scope_transfers(self, agent: str) -> list[dict]:
        s = self.scope
        return self.gate.call(agent, "graph.read", "load_scope_graph",
                              lambda: records.transfers(self._conn(), s.case_id, s.dataset_version, s.wallet,
                                                        s.start_utc, s.end_utc),
                              record_ids=lambda r: [t["tx_id"] for t in r])

    def window_transfers(self, agent: str) -> list[dict]:
        s = self.scope
        return self.gate.call(agent, "graph.read", "load_window_graph",
                              lambda: records.transfers(self._conn(), s.case_id, s.dataset_version, None,
                                                        s.start_utc, s.end_utc),
                              record_ids=lambda r: [])

    def trace_paths(self, agent: str, window: list[dict]) -> dict:
        s = self.scope
        return self.gate.call(agent, "graph.read", "trace_paths",
                              lambda: graph.trace_paths(window, s.wallet, s.start_utc, s.end_utc),
                              record_ids=lambda r: sorted({i for p in r["paths"] for i in p}))

    def compute_patterns(self, agent: str, scoped: list[dict]) -> dict:
        s = self.scope

        def run() -> dict:
            groups = patterns.fan_in_groups(scoped, s.wallet)
            fan = []
            for g in groups:
                last = max(t["timestamp_utc"] for t in scoped if t["tx_id"] in g)
                fan.append({"inbound_ids": g, "outbound_ids": patterns.outflows_after(scoped, s.wallet, last, s.end_utc)})
            return {"fan_in": fan, "parallel": patterns.parallel_groups(scoped),
                    "totals": patterns.flow_totals(scoped, s.wallet)}
        return self.gate.call(agent, "graph.read", "compute_patterns", run,
                              record_ids=lambda r: sorted({i for f in r["fan_in"] for i in f["inbound_ids"] + f["outbound_ids"]}))

    def fetch_records(self, agent: str, ids: list[str]) -> tuple[list[dict], list[str]]:
        s = self.scope
        return self.gate.call(agent, "records.read", "fetch_records",
                              lambda: records.lookup(self._conn(), s.case_id, s.dataset_version, ids),
                              record_ids=lambda r: [x["record_id"] for x in r[0]])

    def context_records(self, agent: str) -> list[dict]:
        s = self.scope
        return self.gate.call(agent, "records.read", "context_records",
                              lambda: records.context_records(self._conn(), s.case_id, s.dataset_version, s.wallet),
                              record_ids=lambda r: [x["record_id"] for x in r])

    def reference_records(self, agent: str) -> list[dict]:
        """Released public references (general typology guidance, no wallet). Same records.read capability."""
        s = self.scope
        return self.gate.call(agent, "records.read", "reference_records",
                              lambda: records.reference_records(self._conn(), s.case_id, s.dataset_version),
                              record_ids=lambda r: [x["record_id"] for x in r])

    def wallet_history(self, agent: str) -> list[dict]:
        s = self.scope
        return self.gate.call(agent, "records.read", "wallet_history",
                              lambda: records.transfers(self._conn(), s.case_id, s.dataset_version, s.wallet),
                              record_ids=lambda r: [])

    def staged(self, agent: str, capability: str, tool: str, value: Any, ids: list[str] | None = None) -> Any:
        """Hand a bounded value between roles through the gate (candidates/alternatives/findings/retry/audit)."""
        return self.gate.call(agent, capability, tool, lambda: value, record_ids=lambda _: ids or [])
