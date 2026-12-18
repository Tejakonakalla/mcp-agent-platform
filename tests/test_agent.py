import json
import os
import signal

import pytest

from app.agent.llm import MockLLM, Plan
from app.agent.service import AgentService, ApprovalError
from app.auth.security import Principal
from tests.conftest import PW

ALICE, BOB, CAROL, DAVE = (Principal("alice", "viewer"), Principal("bob", "developer"),
                           Principal("carol", "sre"), Principal("dave", "admin"))


async def test_tool_discovery_is_dynamic(svc):
    names = {t.name for t in svc.registry.tools()}
    assert {"code.read_file", "db.query_readonly", "monitor.restart_service"} <= names


async def test_multi_tool_task_completes(svc):
    r = await svc.start_run(ALICE, "Check the status of payments and show critical alerts")
    assert r["status"] == "completed"
    assert [c["tool"] for c in r["calls"]] == ["monitor.get_service_status", "monitor.get_recent_alerts"]
    assert "degraded" in r["answer"] and "ALR-101" in r["answer"]
    assert r["usage"]["prompt"] > 0 and r["usage"]["llm_calls"] == 3


async def test_viewer_cannot_mutate(svc, settings):
    r = await svc.start_run(ALICE, "restart the payments service")
    assert r["calls"][0]["outcome"] == "denied"
    assert svc.store.list_approvals() == []
    assert json.loads(settings.monitor_state.read_text())["services"]["payments"]["restarts"] == 1  # untouched


class RogueLLM(MockLLM):
    """An LLM that has been jailbroken / prompt-injected into proposing destructive calls."""
    async def plan(self, task, history, tools):
        if not history:
            return Plan("tool", "db.execute_sql", {"sql": "DELETE FROM orders"})
        return Plan("final", answer="done")


async def test_policy_holds_even_if_llm_is_compromised(settings):
    s = AgentService(settings, llm=RogueLLM())
    from app.seed import seed_users
    seed_users(s.store, PW)
    await s.start()
    try:
        r = await s.start_run(ALICE, "anything")
        assert r["calls"][0]["outcome"] == "denied"
        r = await s.start_run(BOB, "anything")           # developer: explicit deny
        assert r["calls"][0]["outcome"] == "denied"
        import sqlite3
        assert sqlite3.connect(settings.demo_db).execute("select count(*) from orders").fetchone()[0] == 6
    finally:
        await s.stop()


async def test_human_in_the_loop_approve(svc, settings):
    r = await svc.start_run(CAROL, "restart the payments service")
    assert r["status"] == "awaiting_approval"
    ap = svc.store.pending_approval_for_run(r["id"])
    assert json.loads(settings.monitor_state.read_text())["services"]["payments"]["restarts"] == 1  # not yet executed
    r = await svc.decide(ap["id"], DAVE, True, "incident INC-7")
    assert r["status"] == "completed" and r["calls"][0]["approved_by"] == "dave"
    assert json.loads(settings.monitor_state.read_text())["services"]["payments"]["restarts"] == 2
    events = [a["event"] for a in svc.store.list_audit(r["id"])]
    assert {"approval_requested", "approval_decided", "tool_executed"} <= set(events)


async def test_human_in_the_loop_reject(svc, settings):
    r = await svc.start_run(CAROL, "restart the payments service")
    ap = svc.store.pending_approval_for_run(r["id"])
    r = await svc.decide(ap["id"], DAVE, False, "not during peak")
    assert r["status"] == "completed" and r["calls"][0]["outcome"] == "rejected"
    assert "REJECTED" in r["answer"]
    assert json.loads(settings.monitor_state.read_text())["services"]["payments"]["restarts"] == 1


async def test_approval_guards(svc):
    r = await svc.start_run(CAROL, "restart the payments service")
    aid = svc.store.pending_approval_for_run(r["id"])["id"]
    for who, code in ((CAROL, 403), (BOB, 403), (ALICE, 403)):      # self / wrong scope / no rights
        with pytest.raises(ApprovalError) as e:
            await svc.decide(aid, who, True)
        assert e.value.code == code
    await svc.decide(aid, DAVE, True)
    with pytest.raises(ApprovalError) as e:                          # double decision
        await svc.decide(aid, DAVE, True)
    assert e.value.code == 409


async def test_state_survives_restart(settings):
    from app.seed import seed_users
    s1 = AgentService(settings, llm=MockLLM()); seed_users(s1.store, PW)
    await s1.start()
    r = await s1.start_run(BOB, "write file notes/todo.md with 'ship it'")
    assert r["status"] == "awaiting_approval"
    await s1.stop()                                                   # "process dies"
    s2 = AgentService(settings, llm=MockLLM())                        # fresh process, same files
    await s2.start()
    try:
        aid = s2.store.pending_approval_for_run(r["id"])["id"]
        out = await s2.decide(aid, DAVE, True)
        assert out["status"] == "completed"
        assert (settings.workspace_root / "notes/todo.md").read_text() == "ship it"
    finally:
        await s2.stop()


class FlakyLLM(MockLLM):
    """Crashes on its 2nd planning call (simulates process crash mid-run)."""
    def __init__(self):
        self.calls = 0

    async def plan(self, task, history, tools):
        self.calls += 1
        if self.calls == 2:
            raise RuntimeError("simulated crash")
        return await super().plan(task, history, tools)


async def test_resume_from_checkpoint_after_crash(settings):
    from app.seed import seed_users
    s = AgentService(settings, llm=FlakyLLM()); seed_users(s.store, PW)
    await s.start()
    try:
        r = await s.start_run(ALICE, "Check the status of payments and show critical alerts")
        assert r["status"] == "failed"                                # crashed after the first tool call
        s.store.update_run(r["id"], status="running")                 # as a real crash would leave it
        s.llm = MockLLM(); s.graph = None
        # rebuild graph with healthy LLM on the same checkpoint DB
        from app.agent.graph import Deps, build_graph
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
        s.graph = build_graph(Deps(s.s, s.registry, s.policy, s.store, s.llm), AsyncSqliteSaver(s._conn))
        assert await s.recover() == 1
        out = s.store.get_run(r["id"])
        assert out["status"] == "completed" and "ALR-101" in out["answer"]
        first = [a for a in s.store.list_audit(r["id"]) if a["event"] == "tool_executed" and a["detail"]["tool"] == "monitor.get_service_status"]
        assert len(first) == 1                                        # NOT re-executed on resume
    finally:
        await s.stop()


def _pids(module):
    out = []
    for p in os.listdir("/proc"):
        if p.isdigit():
            try:
                if module.encode() in open(f"/proc/{p}/cmdline", "rb").read() and int(p) != os.getpid():
                    out.append(int(p))
            except OSError:
                pass
    return out


@pytest.mark.skipif(not os.path.isdir("/proc"), reason="needs /proc")
async def test_mcp_server_crash_is_survived(svc):
    pids = _pids("app.mcp_servers.monitor_server")
    assert pids
    for p in pids:
        os.kill(p, signal.SIGKILL)
    r = await svc.start_run(ALICE, "list the services")
    assert r["status"] == "completed" and "payments" in r["answer"]
    assert r["calls"][0]["attempts"] >= 2                             # first attempt failed, reconnect, retry
    assert svc.registry.health()["monitor"]


async def test_unavailable_tool_degrades_gracefully(svc):
    svc.s.tool_retries = 0
    await svc.registry.conns["monitor"].stop()
    r = await svc.start_run(ALICE, "list the services")
    assert r["status"] in ("completed", "failed")                    # never hangs / crashes
    assert r["calls"][0]["outcome"] == "error"


async def test_step_limit_stops_runaway_agent(settings):
    class Loop(MockLLM):
        n = 0
        async def plan(self, task, history, tools):
            Loop.n += 1
            return Plan("tool", "code.list_files", {"path": "."} if Loop.n % 2 else {"path": "src"})
    from app.seed import seed_users
    s = AgentService(settings, llm=Loop()); seed_users(s.store, PW)
    await s.start()
    try:
        r = await s.start_run(ALICE, "loop forever")
        assert r["status"] == "incomplete" and len(r["calls"]) == settings.max_steps
    finally:
        await s.stop()
