"""LangGraph orchestration: L -> Light -> Near -> (retry L, max 2 | Watari | fail) -> analyst.

Each node runs one agent with the trusted runtime from config; any passport denial, timeout or
unresolved verification routes to `fail`, which records the reason and produces no report."""
from __future__ import annotations

from typing import Any, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from .agents import l, light, near, watari
from .agents.runtime import Runtime
from .passports.gate import PassportDenied, RunTimeout


class RunState(TypedDict, total=False):
    case_id: int
    run_id: str
    dataset_version: int
    wallet: str
    start_utc: str
    end_utc: str
    candidates: list[dict[str, Any]]
    alternatives: dict[str, list[dict[str, Any]]]
    findings: list[dict[str, Any]]
    unresolved: list[dict[str, Any]]
    retry_count: int
    retry_targets: list[str]
    trace: dict[str, Any]
    committed: bool
    error: dict[str, Any] | None
    path: list[str]


def _node(name: str, fn):
    def wrapped(state: RunState, config: RunnableConfig) -> dict[str, Any]:
        rt: Runtime = config["configurable"]["runtime"]
        hook = rt.options.get("before_node")
        if hook:
            hook(name)
        try:
            out = fn(state, rt)
        except PassportDenied as e:
            out = {"error": {"code": "PASSPORT_DENIED", "message": str(e), "agent": e.agent_id, "tool": e.tool,
                             "reason_code": e.reason_code}}
        except RunTimeout as e:
            out = {"error": {"code": "TIMEOUT", "message": str(e)}}
        return {**out, "path": [*(state.get("path") or []), name]}
    return wrapped


def _fail(state: RunState, config: RunnableConfig) -> dict[str, Any]:
    rt: Runtime = config["configurable"]["runtime"]
    rt.options["on_fail"](state.get("error") or {"code": "UNKNOWN", "message": "run failed"})
    return {"path": [*(state.get("path") or []), "fail"]}


def _after(next_node: str):
    return lambda s: "fail" if s.get("error") else next_node


def _after_near(s: RunState) -> str:
    if s.get("error"):
        return "fail"
    if s.get("retry_targets"):
        return "l"
    return "watari"


def build(mode: str = "full"):
    g = StateGraph(RunState)
    g.add_node("l", _node("l", l.run))
    g.add_node("fail", _fail)
    g.add_edge(START, "l")
    if mode == "baseline":
        g.add_node("archive", _node("archive", lambda s, rt: watari.run(s, rt, baseline=True)))
        g.add_conditional_edges("l", _after("archive"), {"archive": "archive", "fail": "fail"})
        g.add_conditional_edges("archive", _after(END), {END: END, "fail": "fail"})
    else:
        g.add_node("light", _node("light", light.run))
        g.add_node("near", _node("near", near.run))
        g.add_node("watari", _node("watari", watari.run))
        g.add_conditional_edges("l", _after("light"), {"light": "light", "fail": "fail"})
        g.add_conditional_edges("light", _after("near"), {"near": "near", "fail": "fail"})
        g.add_conditional_edges("near", _after_near, {"l": "l", "watari": "watari", "fail": "fail"})
        g.add_conditional_edges("watari", _after(END), {END: END, "fail": "fail"})
    g.add_edge("fail", END)
    return g.compile()


GRAPHS = {"full": build("full"), "baseline": build("baseline")}
