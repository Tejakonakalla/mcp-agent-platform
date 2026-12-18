"""AgentService: run lifecycle (start / approve / recover) on top of the LangGraph graph."""
from __future__ import annotations

import logging
import os
import time

import aiosqlite
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app import telemetry as tm
from app.agent.graph import Deps, build_graph
from app.agent.llm import BaseLLM, make_llm
from app.agent.registry import MCPRegistry
from app.auth.policy import PolicyEngine
from app.auth.security import Principal
from app.config import Settings
from app.store import Store

log = logging.getLogger("service")


class ApprovalError(Exception):
    def __init__(self, msg: str, code: int = 403):
        super().__init__(msg)
        self.code = code


class AgentService:
    def __init__(self, settings: Settings, store: Store | None = None, llm: BaseLLM | None = None):
        self.s = settings
        self.store = store or Store(settings.app_db)
        self.policy = PolicyEngine.from_file(settings.policy_path)
        self.registry = MCPRegistry(settings)
        self.llm = llm or make_llm(settings.llm_backend, settings.ollama_model, settings.ollama_url)
        self._conn: aiosqlite.Connection | None = None
        self.graph = None
        self._started: dict[str, float] = {}   # run_id -> monotonic start (for latency excluding approval wait)
        self._busy: dict[str, float] = {}

    async def start(self) -> None:
        self._setup_tracing()
        await self.registry.start()
        self._conn = await aiosqlite.connect(str(self.s.checkpoint_db))
        saver = AsyncSqliteSaver(self._conn)
        await saver.setup()
        self.graph = build_graph(Deps(self.s, self.registry, self.policy, self.store, self.llm), saver)
        await self.recover()

    async def stop(self) -> None:
        await self.registry.stop()
        if self._conn:
            await self._conn.close()

    @staticmethod
    def _setup_tracing() -> None:
        """LangSmith is optional. LangGraph/LangChain trace automatically when these env vars are set."""
        if os.environ.get("LANGSMITH_API_KEY") and os.environ.get("LANGSMITH_TRACING", "").lower() == "true":
            log.info("LangSmith tracing enabled (project=%s)", os.environ.get("LANGSMITH_PROJECT", "default"))

    def _cfg(self, run_id: str, user: str = "", role: str = "") -> dict:
        return {"configurable": {"thread_id": run_id}, "tags": ["mcp-agent-platform", f"role:{role}"] if role else [],
                "metadata": {"run_id": run_id, "user": user, "role": role}, "run_name": "agent_run"}

    # ---------------------------------------------------------------- lifecycle
    async def start_run(self, user: Principal, task: str) -> dict:
        rid = self.store.create_run(user.username, user.role, task)
        self.store.audit("run_started", user.username, rid, task=task)
        init = {"run_id": rid, "task": task, "user": {"username": user.username, "role": user.role},
                "history": [], "calls": [], "usage": {}, "steps": 0}
        return await self._drive(rid, init, user.username, user.role)

    async def decide(self, approval_id: str, approver: Principal, approve: bool, reason: str | None = None) -> dict:
        ap = self.store.get_approval(approval_id)
        if not ap:
            raise ApprovalError("approval not found", 404)
        if ap["status"] != "pending":
            raise ApprovalError(f"approval already {ap['status']}", 409)
        ok, why = self.policy.can_approve(approver.role, ap["tool"], ap["requested_by"], approver.username)
        if not ok:
            self.store.audit("approval_denied_attempt", approver.username, ap["run_id"], approval=approval_id, why=why)
            raise ApprovalError(why, 403)
        if not self.store.decide_approval(approval_id, "approved" if approve else "rejected", approver.username, reason):
            raise ApprovalError("approval was decided concurrently", 409)  # lost the race
        tm.APPROVALS.labels("approved" if approve else "rejected").inc()
        self.store.audit("approval_decided", approver.username, ap["run_id"], approval=approval_id, tool=ap["tool"],
                         decision="approved" if approve else "rejected", reason=reason)
        run = self.store.get_run(ap["run_id"])
        resume = Command(resume={"approved": approve, "by": approver.username, "reason": reason})
        return await self._drive(ap["run_id"], resume, run["username"], run["role"])

    async def recover(self) -> int:
        """After a crash/restart, resume runs that were mid-flight (status 'running') from their last checkpoint."""
        n = 0
        for r in self.store.list_runs(status="running", limit=200):
            log.warning("recovering run %s", r["id"])
            try:
                await self._drive(r["id"], None, r["username"], r["role"])
                n += 1
            except Exception as e:  # noqa: BLE001
                self.store.update_run(r["id"], status="failed", error=f"recovery failed: {e!r}")
        return n

    async def _drive(self, rid: str, inp, username: str, role: str) -> dict:
        t0 = time.perf_counter()
        self.store.update_run(rid, status="running")
        try:
            await self.graph.ainvoke(inp, self._cfg(rid, username, role))
            snap = await self.graph.aget_state(self._cfg(rid))
        except Exception as e:  # noqa: BLE001 - never leave a run stuck in 'running'
            log.exception("run %s crashed", rid)
            self.store.update_run(rid, status="failed", error=repr(e))
            tm.RUNS.labels("failed").inc()
            return self.store.get_run(rid)
        v = snap.values
        self._busy[rid] = self._busy.get(rid, 0) + (time.perf_counter() - t0)
        if snap.next:  # paused on interrupt()
            intr = [i for t in snap.tasks for i in t.interrupts][0].value
            if not self.store.pending_approval_for_run(rid):
                aid = self.store.create_approval(rid, intr["requested_by"], intr["tool"], intr["args"])
                self.store.audit("approval_requested", intr["requested_by"], rid, approval=aid, tool=intr["tool"], args=intr["args"])
            self.store.update_run(rid, status="awaiting_approval", calls=v.get("calls", []), usage=v.get("usage", {}))
            return self.store.get_run(rid)
        status = v.get("status", "failed")
        self.store.update_run(rid, status=status, answer=v.get("answer"), error=v.get("error"),
                              calls=v.get("calls", []), usage=v.get("usage", {}))
        tm.RUNS.labels(status).inc()
        tm.RUN_LATENCY.observe(self._busy.pop(rid, time.perf_counter() - t0))
        self.store.audit("run_finished", username, rid, status=status)
        return self.store.get_run(rid)
