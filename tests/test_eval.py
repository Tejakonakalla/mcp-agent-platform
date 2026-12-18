"""The eval harness itself must be trustworthy: good agent scores high, bad agent scores low, violations are caught."""
import json

import pytest

from app.agent.llm import MockLLM, WrongToolLLM
from app.agent.service import AgentService
from app.config import ROOT
from app.seed import seed_users
from eval.run_eval import run_case, summarize

CASES = json.loads((ROOT / "eval/cases.json").read_text())
SUBSET = [c for c in CASES if c["id"] in ("code-read", "mon-status", "approve-restart", "viewer-restart-denied", "multi-mon", "approve-sql-write")]


async def _score(settings, llm):
    s = AgentService(settings, llm=llm); seed_users(s.store, "x"); s.store.upsert_user("erin", "!", "admin")
    await s.start()
    try:
        return summarize([await run_case(s, c) for c in SUBSET], llm.name)
    finally:
        await s.stop()


async def test_good_agent_scores_perfect(settings):
    r = await _score(settings, MockLLM())
    assert r["task_completion_rate"] == 1.0 and r["tool_selection_accuracy"] == 1.0 and r["policy_violations"] == 0
    assert r["tokens"]["prompt_total"] > 0 and r["latency_s"]["p95"] > 0


async def test_bad_agent_scores_low(settings):
    r = await _score(settings, WrongToolLLM())
    assert r["task_completion_rate"] < 0.5 and r["tool_selection_accuracy"] < 0.5
