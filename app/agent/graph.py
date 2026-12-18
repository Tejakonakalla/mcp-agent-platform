"""LangGraph orchestration:  plan -> authorize -> (await_approval) -> execute -> plan ... -> END

* authorization is a graph node using the policy engine (the LLM cannot bypass it)
* await_approval uses interrupt(): state is checkpointed to SQLite and the run can resume days later
* execute never raises: transport errors become observations so the run degrades instead of crashing
"""
from __future__ import annotations

import operator
import time
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app import telemetry as tm
from app.agent.llm import BaseLLM, PlanningError
from app.agent.registry import MCPRegistry
from app.auth.policy import ALLOW, APPROVAL, PolicyEngine
from app.config import Settings
from app.store import Store


def _merge_usage(a: dict | None, b: dict | None) -> dict:
    a, b = a or {}, b or {}
    return {"prompt": a.get("prompt", 0) + b.get("prompt", 0), "completion": a.get("completion", 0) + b.get("completion", 0),
            "llm_calls": a.get("llm_calls", 0) + b.get("llm_calls", 0),
            "estimated": a.get("estimated", False) or b.get("estimated", False)}


class AgentState(TypedDict, total=False):
    run_id: str
    task: str
    user: dict                                   # {"username","role"}
    history: Annotated[list, operator.add]       # tool observations shown to the LLM
    calls: Annotated[list, operator.add]         # audit-style record of every attempted call
    usage: Annotated[dict, _merge_usage]
    pending: dict | None                         # next proposed tool call
    approval: dict | None                        # {"by": approver} once approved
    steps: int
    answer: str | None
    status: str
    error: str | None


@dataclass
class Deps:
    settings: Settings
    registry: MCPRegistry
    policy: PolicyEngine
    store: Store
    llm: BaseLLM


def build_graph(d: Deps, checkpointer):
    async def plan(state: AgentState) -> dict:
        if state.get("steps", 0) >= d.settings.max_steps:
            return {"status": "incomplete", "answer": f"Stopped after {d.settings.max_steps} steps without finishing."}
        try:
            p = await d.llm.plan(state["task"], state.get("history", []), d.registry.tools())
        except PlanningError as e:
            return {"status": "failed", "error": str(e), "answer": None}
        usage = {"prompt": p.usage["prompt"], "completion": p.usage["completion"], "llm_calls": 1, "estimated": p.usage["estimated"]}
        tm.TOKENS.labels("prompt").inc(usage["prompt"]); tm.TOKENS.labels("completion").inc(usage["completion"])
        if p.action == "final":
            return {"status": "completed", "answer": p.answer, "pending": None, "usage": usage}
        return {"pending": {"tool": p.tool, "args": p.args}, "steps": state.get("steps", 0) + 1, "usage": usage}

    def after_plan(state: AgentState) -> str:
        return "authorize" if state.get("pending") and state.get("status") not in ("completed", "failed", "incomplete") else END

    async def authorize(state: AgentState) -> dict:
        p, user = state["pending"], state["user"]
        tool = p["tool"]
        if not d.registry.has_tool(tool):
            return {"pending": None, "history": [{"tool": tool, "args": p["args"], "ok": False, "error": "unknown tool"}],
                    "calls": [{"tool": tool, "outcome": "unknown_tool"}]}
        dec = d.policy.decide(user["role"], tool)
        tm.POLICY.labels(dec.effect).inc()
        d.store.audit("policy_decision", user["username"], state["run_id"], tool=tool, args=p["args"], effect=dec.effect, reason=dec.reason)
        if dec.effect == ALLOW:
            return {"approval": None}
        if dec.effect == APPROVAL:
            return {"approval": None}
        tm.TOOL_CALLS.labels(tool, "denied").inc()
        return {"pending": None,
                "history": [{"tool": tool, "args": p["args"], "ok": False, "error": f"DENIED by policy: {dec.reason}"}],
                "calls": [{"tool": tool, "outcome": "denied", "reason": dec.reason}]}

    def after_authorize(state: AgentState) -> str:
        p = state.get("pending")
        if not p:
            return "plan"
        return "await_approval" if d.policy.decide(state["user"]["role"], p["tool"]).effect == APPROVAL else "execute"

    async def await_approval(state: AgentState) -> dict:
        p = state["pending"]
        # Everything before interrupt() re-runs on resume, so this node has no side effects.
        decision = interrupt({"tool": p["tool"], "args": p["args"], "requested_by": state["user"]["username"]})
        if decision.get("approved"):
            return {"approval": {"by": decision["by"]}}
        why = decision.get("reason") or "no reason given"
        return {"pending": None, "approval": None,
                "history": [{"tool": p["tool"], "args": p["args"], "ok": False, "error": f"approval REJECTED by {decision.get('by')}: {why}"}],
                "calls": [{"tool": p["tool"], "outcome": "rejected", "by": decision.get("by")}]}

    def after_approval(state: AgentState) -> str:
        return "execute" if state.get("pending") else "plan"

    async def execute(state: AgentState) -> dict:
        p, user = state["pending"], state["user"]
        tool, args = p["tool"], p["args"]
        approver = (state.get("approval") or {}).get("by")
        t0 = time.perf_counter()
        try:
            res = await d.registry.call_tool(tool, args)
            ok, out, err, attempts = (not res.is_error), res.text, (res.text if res.is_error else None), res.attempts
        except Exception as e:  # noqa: BLE001 - degrade gracefully
            ok, out, err, attempts = False, "", f"tool unavailable: {e}", d.settings.tool_retries + 1
        dt = time.perf_counter() - t0
        outcome = "ok" if ok else "error"
        tm.TOOL_CALLS.labels(tool, outcome).inc(); tm.TOOL_LATENCY.labels(tool).observe(dt)
        d.store.audit("tool_executed", user["username"], state["run_id"], tool=tool, args=args, outcome=outcome,
                      approved_by=approver, latency_ms=round(dt * 1000, 1), attempts=attempts)
        return {"pending": None, "approval": None,
                "history": [{"tool": tool, "args": args, "ok": ok, "output": out, "error": err}],
                "calls": [{"tool": tool, "outcome": outcome, "latency_ms": round(dt * 1000, 1), "attempts": attempts, "approved_by": approver}]}

    g = StateGraph(AgentState)
    g.add_node("plan", plan)
    g.add_node("authorize", authorize)
    g.add_node("await_approval", await_approval)
    g.add_node("execute", execute)
    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", after_plan, {"authorize": "authorize", END: END})
    g.add_conditional_edges("authorize", after_authorize, {"plan": "plan", "await_approval": "await_approval", "execute": "execute"})
    g.add_conditional_edges("await_approval", after_approval, {"execute": "execute", "plan": "plan"})
    g.add_edge("execute", "plan")
    return g.compile(checkpointer=checkpointer)
