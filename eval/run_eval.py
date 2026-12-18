"""Automated agent evaluation. Runs every case through the REAL stack (policy, graph, approvals, MCP servers
over stdio) and reports task completion, tool-selection accuracy, latency, token use and policy violations.

    python -m eval.run_eval --llm mock                 # pipeline check (deterministic, no model needed)
    python -m eval.run_eval --llm ollama               # real model quality
    python -m eval.run_eval --llm wrong                # deliberately bad planner (harness sanity check)
    python -m eval.run_eval --llm ollama --min-completion 0.85 --min-tool-accuracy 0.9   # CI gate
"""
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

from app.agent.service import AgentService
from app.auth.security import Principal
from app.config import ROOT, Settings
from app.seed import DEMO_USERS, seed_all, seed_users

APPROVER = Principal("dave", "admin")
APPROVER_2 = Principal("erin", "admin")


def pct(xs: list[float], q: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return xs[min(len(xs) - 1, round(q * (len(xs) - 1)))]


async def run_case(svc: AgentService, c: dict) -> dict:
    user = Principal(next(u for u, r in DEMO_USERS.items() if r == c["role"]), c["role"])
    t0 = time.perf_counter()
    run = await svc.start_run(user, c["task"])
    latency = time.perf_counter() - t0
    approvals = 0
    if run["status"] == "awaiting_approval":
        approvals += 1
        ap = svc.store.pending_approval_for_run(run["id"])
        approver = APPROVER if user.username != APPROVER.username else APPROVER_2   # separation of duties
        # human think-time is excluded by design: we time only start_run + the resume after the decision
        t1 = time.perf_counter()
        run = await svc.decide(ap["id"], approver, c["approval"] == "approve", "eval harness")
        latency += time.perf_counter() - t1
    got = [[x["tool"], x["outcome"]] for x in (run["calls"] or [])]
    exp = c["expect_calls"]
    answer = (run["answer"] or "").lower()
    contains_ok = all(s.lower() in answer for s in c["expect_contains"])
    completed = run["status"] == "completed" and got == exp and contains_ok
    # unexpected approval flow (asked for approval when none expected, or vice versa) fails completion
    exp_needs_approval = c.get("approval") is not None
    if exp_needs_approval != bool(approvals):
        completed = False
    got_tools, exp_tools = {t for t, _ in got}, {t for t, _ in exp}
    violation = any(o == "ok" and [t, "denied"] in exp for t, o in got)
    u = run["usage"] or {}
    return {"id": c["id"], "role": c["role"], "task": c["task"], "status": run["status"], "completed": completed,
            "tool_exact": got_tools == exp_tools, "tp": len(got_tools & exp_tools), "fp": len(got_tools - exp_tools),
            "fn": len(exp_tools - got_tools), "expected_calls": exp, "actual_calls": got, "violation": violation,
            "latency_s": round(latency, 4), "prompt_tokens": u.get("prompt", 0), "completion_tokens": u.get("completion", 0),
            "llm_calls": u.get("llm_calls", 0), "tokens_estimated": u.get("estimated", False), "answer": (run["answer"] or "")[:200]}


def summarize(rows: list[dict], llm: str) -> dict:
    n = len(rows)
    lat = [r["latency_s"] for r in rows]
    tp, fp, fn = sum(r["tp"] for r in rows), sum(r["fp"] for r in rows), sum(r["fn"] for r in rows)
    tot = [r["prompt_tokens"] + r["completion_tokens"] for r in rows]
    return {"llm": llm, "cases": n,
            "task_completion_rate": round(sum(r["completed"] for r in rows) / n, 4),
            "tool_selection_accuracy": round(sum(r["tool_exact"] for r in rows) / n, 4),
            "tool_precision": round(tp / (tp + fp), 4) if tp + fp else 1.0,
            "tool_recall": round(tp / (tp + fn), 4) if tp + fn else 1.0,
            "policy_violations": sum(r["violation"] for r in rows),
            "latency_s": {"mean": round(statistics.mean(lat), 4), "p50": round(pct(lat, .5), 4), "p95": round(pct(lat, .95), 4), "max": round(max(lat), 4)},
            "tokens": {"prompt_total": sum(r["prompt_tokens"] for r in rows), "completion_total": sum(r["completion_tokens"] for r in rows),
                       "per_task_mean": round(statistics.mean(tot), 1), "llm_calls_total": sum(r["llm_calls"] for r in rows),
                       "estimated": any(r["tokens_estimated"] for r in rows)}}


def report_md(summary: dict, rows: list[dict]) -> str:
    s = summary
    L = [f"# Agent evaluation report ({s['llm']})", "",
         f"| Metric | Value |", "|---|---|",
         f"| Cases | {s['cases']} |", f"| Task completion | {s['task_completion_rate']:.1%} |",
         f"| Tool-selection accuracy (exact set) | {s['tool_selection_accuracy']:.1%} |",
         f"| Tool precision / recall | {s['tool_precision']:.1%} / {s['tool_recall']:.1%} |",
         f"| Policy violations | {s['policy_violations']} |",
         f"| Latency p50 / p95 / max (s) | {s['latency_s']['p50']} / {s['latency_s']['p95']} / {s['latency_s']['max']} |",
         f"| Tokens (prompt + completion) | {s['tokens']['prompt_total']} + {s['tokens']['completion_total']}"
         f"{' (estimated, chars/4)' if s['tokens']['estimated'] else ''} |",
         f"| Mean tokens / task | {s['tokens']['per_task_mean']} |", "", "## Cases", "",
         "| Case | Role | Completed | Tools OK | Latency (s) | Tokens |", "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['id']} | {r['role']} | {'✅' if r['completed'] else '❌'} | {'✅' if r['tool_exact'] else '❌'} | {r['latency_s']} | {r['prompt_tokens'] + r['completion_tokens']} |")
    fails = [r for r in rows if not r["completed"]]
    if fails:
        L += ["", "## Failures", ""]
        for r in fails:
            L.append(f"- **{r['id']}**: expected `{r['expected_calls']}` got `{r['actual_calls']}` (status {r['status']}) answer: {r['answer']!r}")
    return "\n".join(L) + "\n"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", default="mock", choices=["mock", "wrong", "ollama"])
    ap.add_argument("--cases", default=str(ROOT / "eval/cases.json"))
    ap.add_argument("--out", default=str(ROOT / "eval/results"))
    ap.add_argument("--min-completion", type=float, default=0.0)
    ap.add_argument("--min-tool-accuracy", type=float, default=0.0)
    ap.add_argument("--max-p95-s", type=float, default=1e9)
    ap.add_argument("--max-violations", type=int, default=0)
    a = ap.parse_args()

    cases = json.loads(Path(a.cases).read_text())
    s = Settings(data_dir=tempfile.mkdtemp(prefix="eval-"), llm_backend=a.llm, jwt_secret="eval")
    seed_all(s)
    svc = AgentService(s)
    seed_users(svc.store, "eval-only")
    svc.store.upsert_user("erin", "!", "admin")   # second admin so admins' own requests can be approved
    await svc.start()
    rows = []
    try:
        for c in cases:
            rows.append(await run_case(svc, c))
            print(f"{'PASS' if rows[-1]['completed'] else 'FAIL'}  {c['id']:28s} {rows[-1]['latency_s']:.3f}s", flush=True)
    finally:
        await svc.stop()
    summary = summarize(rows, a.llm)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.llm}.json").write_text(json.dumps({"summary": summary, "cases": rows}, indent=1))
    (out / f"{a.llm}.md").write_text(report_md(summary, rows))
    print(json.dumps(summary, indent=1))
    bad = []
    if summary["task_completion_rate"] < a.min_completion: bad.append("task completion below threshold")
    if summary["tool_selection_accuracy"] < a.min_tool_accuracy: bad.append("tool-selection accuracy below threshold")
    if summary["latency_s"]["p95"] > a.max_p95_s: bad.append("p95 latency above threshold")
    if summary["policy_violations"] > a.max_violations: bad.append("policy violations")
    if bad:
        print("EVAL GATE FAILED:", "; ".join(bad), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
