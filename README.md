# Secure MCP-Based Agentic Developer & Operations Platform

An agent platform where an LLM can use **real tools over MCP** (source code, a SQL database, a monitoring system) without being trusted. Every tool call passes through authentication, a role-based **default-deny** policy, and, for risky actions, a **human approval** that survives restarts. Every run is measured by an automated evaluation harness.

**Stack:** Python · MCP · LangGraph · FastAPI · OAuth2/JWT · Docker · Kubernetes · LangSmith (optional) · Ollama (local, no paid API keys)

```
                  OAuth2 password flow → JWT bearer
 user ───────────────► FastAPI  ──────────────┐
  ▲  approve/reject     │  /runs /approvals   │  Prometheus /metrics
  │  (other user)       ▼                     │  audit log (SQLite)
  │              ┌─ LangGraph agent ──────────┴────────────────────────┐
  │              │ plan(LLM) → authorize(policy) ─ allow ──► execute ──┐│
  └──────────────┤                    │ approval → await_approval ─────┘│  state checkpointed
                 │                    └ deny → back to plan             │  to SQLite after every step
                 └──────────────────────┬──────────────────────────────┘
                                        │ MCP (stdio), supervised, retry + reconnect
                       ┌────────────────┼─────────────────┐
                  code server       db server        monitor server
                (git, files)   (read-only SQL;     (status, metrics,
                               write = approval)    alerts, restart)
```

## Screenshots

Captured from the running app with the offline demo model (`LLM_BACKEND=mock`), using the seeded demo users.

**Sign in** with a demo user.

<img width="1600" height="1000" alt="01-login" src="https://github.com/user-attachments/assets/4e25a86d-61e3-41eb-91a0-fddcc90ae6b0" />


**Risky action pauses for approval.** An SRE asks to restart a service. Nothing runs until a different user approves.

<img width="1600" height="1000" alt="02-console-approval" src="https://github.com/user-attachments/assets/a647fe0f-1082-4894-9f72-80388561ca86" />

**Approvals queue.** An admin sees the reason and approves or rejects. Self-approval is refused.

<img width="1600" height="1000" alt="03-approvals" src="https://github.com/user-attachments/assets/81641120-7e7c-4662-933d-822ab91f6e25" />


**Allowed task runs.** Read-only tools execute right away, with a step timeline and token counts.

<img width="1600" height="1000" alt="04-console-result" src="https://github.com/user-attachments/assets/4452c91d-4334-46d9-a978-5c73f905a595" />


**Blocked by policy.** A viewer asks for the same restart and the policy denies it by default.
<img width="1600" height="1000" alt="07-blocked" src="https://github.com/user-attachments/assets/10dd49e7-128e-4b1f-b301-d77be6b7f41f" />



**Tools & access.** Tools are discovered from the MCP servers, each tagged with what your role may do.
<img width="1600" height="1000" alt="05-tools" src="https://github.com/user-attachments/assets/a3f3f1dd-bbaa-40dd-8fdc-fc38e7471779" />



**Audit log.** Every login, policy decision, approval and tool call is recorded (admin only).
<img width="1600" height="1000" alt="06-audit" src="https://github.com/user-attachments/assets/b9568523-2695-4308-a021-92aa3c8cf819" />


## What it does, mapped to the resume bullets

| Resume claim | Where it lives | How it's verified |
|---|---|---|
| Custom MCP servers; standardized tool discovery across code, DB, monitoring | `app/mcp_servers/*` (3 servers, 15 tools); `app/agent/registry.py` discovers tools at runtime via `list_tools` | `test_tool_discovery_is_dynamic`, `test_mcp_servers.py` (path traversal, symlink escape, SQL injection, DDL) |
| LangGraph orchestration | `app/agent/graph.py` (plan → authorize → approval → execute loop) | `tests/test_agent.py` |
| Agent authorization (OAuth2) | `app/auth/security.py`, `app/api/main.py` | forged token, wrong secret, role-from-DB tests in `test_api.py` |
| Role-based tool permissions | `app/auth/policy.json` + `policy.py` (deny > approval > allow > default deny) | `test_policy.py`; `test_policy_holds_even_if_llm_is_compromised` |
| Human-in-the-loop approvals | LangGraph `interrupt()`; `/approvals`; separation of duties, per-role approval scope, atomic decide | approve / reject / self-approval / wrong-role / double-decide tests |
| Persistent state | SQLite checkpointer + SQLite store | `test_state_survives_restart` (new process, same files) |
| Fault-tolerant execution | per-call timeout, retry with backoff, **server reconnect**, step limit, tools errors become observations, crash recovery from checkpoint | `test_mcp_server_crash_is_survived` (SIGKILLs the MCP server mid-session), `test_resume_from_checkpoint_after_crash` (no tool re-executed), `test_step_limit…` |
| Evaluation pipeline: task completion, tool-selection accuracy, latency, tokens | `eval/run_eval.py`, `eval/cases.json` (26 cases) | `test_eval.py`: a good agent scores 100%, a deliberately bad one scores <50% |
| Observability | Prometheus `/metrics`, append-only audit log, optional LangSmith tracing | `test_health_and_metrics` |
| Docker / Kubernetes | `Dockerfile`, `docker-compose.yml`, `deploy/k8s/` | **see "Not verified" below** |

## Quick start (no API keys, no GPU)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt

# 1. create demo data + users (prints one random password per user)
export JWT_SECRET=$(openssl rand -hex 32)
python -m app.seed

# 2a. try it WITHOUT a model (deterministic router, great for a first look)
LLM_BACKEND=mock uvicorn app.api.main:app_factory --factory --port 8000

# 2b. or with a real local model
ollama pull llama3.2
LLM_BACKEND=ollama uvicorn app.api.main:app_factory --factory --port 8000
```

Open <http://localhost:8000/> for the web interface (sign in, run tasks, approve requests, browse tools, read the audit log). The raw API explorer is at <http://localhost:8000/docs>.

> **Intel Mac note:** if `pip` tries to compile `bcrypt` or `cryptography`, run `pip install --upgrade pip` first, then `pip install --only-binary=:all: -r requirements-dev.txt`.

| User | Role | Can do |
|---|---|---|
| alice | viewer | read code, read-only metadata, monitoring reads |
| bob | developer | + git log, SELECT queries; `write_file` needs approval; SQL writes denied |
| carol | sre | + all monitoring; `restart_service` needs approval |
| dave | admin | everything, but writes still need approval **from a different user** |

### Demo script (curl)

```bash
B=http://localhost:8000
tok() { curl -s -X POST $B/auth/token -d "username=$1&password=$2" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])"; }
C=$(tok carol '<carol-password>'); D=$(tok dave '<dave-password>')

# carol (sre) asks for a restart -> paused for approval, nothing executed yet
curl -s -X POST $B/runs -H "Authorization: Bearer $C" -H 'content-type: application/json' \
     -d '{"task":"Restart the payments service"}'           # status: awaiting_approval

# carol cannot approve her own request (403); dave (admin) can
curl -s $B/approvals -H "Authorization: Bearer $D"
curl -s -X POST $B/approvals/<id>/decision -H "Authorization: Bearer $D" -H 'content-type: application/json' \
     -d '{"approve":true,"reason":"INC-42"}'                # run resumes and completes

curl -s $B/audit -H "Authorization: Bearer $D"              # who asked, who approved, what ran
curl -s $B/metrics | grep agent_
```

## Security model

* **The LLM is untrusted.** It only *proposes* tool calls. Authorization happens in a graph node using the policy engine, so a jailbroken or prompt-injected model cannot exceed the user's role (tested with a `RogueLLM` that tries `DELETE FROM orders`).
* **Default deny.** Unknown role, unknown tool, or no matching allow rule → denied. `deny` beats `approval` beats `allow`.
* **Identity propagates.** The agent acts with the *requesting user's* role, read from the database on every request, not from the token claim.
* **Separation of duties.** Nobody approves their own request; approvers must hold `can_approve` for that tool; the approval decision is a single atomic `UPDATE … WHERE status='pending'` (no double-decide race).
* **Defence in depth inside the servers.** The code server confines paths to the workspace (symlink-safe) and refuses `.git`; the DB server reads through a `mode=ro` connection with `query_only`, allows one statement, and validates identifiers; writes are a separate tool.
* **Tool output is untrusted data.** It is delimited in the prompt and the system prompt tells the model to ignore instructions inside it. Real protection is the policy layer above, not the prompt.
* **Audit.** Every policy decision, approval, and execution is appended to the `audit` table (admin-only `/audit`).

## Evaluation & observability

```bash
python -m eval.run_eval --llm mock                    # pipeline check, deterministic
python -m eval.run_eval --llm ollama                  # REAL model quality (needs ollama)
python -m eval.run_eval --llm ollama --min-completion 0.85 --min-tool-accuracy 0.9 --max-p95-s 30   # CI gate (exit 1 on regress)
```

Each case runs through the real stack (policy, approvals, MCP servers over stdio). Reported: **task completion** (right status + right tool/outcome sequence + expected content), **tool-selection accuracy** (exact tool set; plus precision/recall), **latency** (p50/p95; human approval wait excluded), **tokens** (prompt/completion, from Ollama usage metadata), and **policy violations** (must be 0). Reports land in `eval/results/<llm>.{json,md}`.

> **Read this before quoting numbers.** The committed `eval/results/mock.*` report (26/26) is produced by a keyword router I wrote alongside the cases. It proves the *platform* (auth, approvals, MCP, metrics) works end to end; it says nothing about model quality, and its tokens are estimated (chars/4). The harness's discriminating power is shown by `--llm wrong`, a deliberately bad planner, which scores 11.5% and fails the gate. **Run `--llm ollama` yourself and report *those* numbers.**

Metrics at `/metrics`: `agent_tool_calls_total{tool,outcome}`, `agent_tool_latency_seconds`, `agent_run_latency_seconds`, `agent_llm_tokens_total{kind}`, `agent_policy_decisions_total{effect}`, `agent_approvals_total`, `mcp_reconnects_total{server}`.

**LangSmith (optional, off by default):** set `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY=…`, `LANGSMITH_PROJECT=…`. LangGraph/LangChain then trace every run; runs are tagged with `role:<role>` and carry `run_id`/`user` metadata.

## Deploy

```bash
# Docker
export JWT_SECRET=$(openssl rand -hex 32)
docker compose up --build                  # mock LLM by default
docker compose --profile llm up -d && docker compose exec ollama ollama pull llama3.2   # + local model (LLM_BACKEND=ollama)
docker compose exec api python -m app.seed # create demo users, prints passwords

# Kubernetes
docker build -t <registry>/mcp-agent-platform:1.0.0 . && docker push <registry>/mcp-agent-platform:1.0.0   # then edit the image in 40-api.yaml
kubectl apply -f deploy/k8s/00-namespace.yaml
kubectl -n mcp-agent create secret generic agent-secrets --from-literal=JWT_SECRET="$(openssl rand -hex 32)" --from-literal=LANGSMITH_API_KEY=""
kubectl apply -f deploy/k8s/20-config.yaml -f deploy/k8s/30-storage.yaml -f deploy/k8s/40-api.yaml -f deploy/k8s/50-ollama.yaml -f deploy/k8s/60-networkpolicy.yaml
kubectl -n mcp-agent exec deploy/agent-api -- python -m app.seed
```

Hardening included: non-root, read-only root filesystem, dropped capabilities, `restricted` Pod Security level, default-deny NetworkPolicy, secrets from `Secret` not images, readiness/liveness probes, Prometheus scrape annotations.

## Tests

```bash
pytest -q          # 35 tests, ~50s (each spawns real MCP server subprocesses)
```

## Verified vs. not verified (honest status)

**Verified in development:** all 35 tests; the eval harness (mock + deliberately-bad planner + gate exit code); a clean-venv install from `requirements.txt`; the real HTTP flow through `uvicorn` (login, run, pending approval, self-approval blocked, admin approval, metrics); clean failure when the LLM is unreachable; `docker compose config` and YAML parsing of all manifests.

**Not verified (no Docker daemon, cluster, Ollama, or LangSmith account in the build sandbox):**
the Docker image build, running the K8s manifests on a cluster, the Ollama-backed agent (prompting quality with a small model will need tuning — expect `llama3.2` to be weaker than the mock at tool selection, which is exactly what the eval is for), and live LangSmith traces.

## Known limitations

* **Single replica.** Users, approvals and checkpoints are SQLite on one volume. Scaling out means Postgres (`langgraph-checkpoint-postgres` + a Postgres `Store`).
* **OAuth2** here is the password flow issuing HS256 JWTs. In production you'd delegate to an OIDC provider (Keycloak, Okta, Entra) and validate its JWKS; the `current_user` dependency is the single place to change.
* **Simulated infrastructure.** The "monitoring" server reads/writes a JSON file; the DB is SQLite. The MCP *interfaces* are the real thing; swapping in Prometheus/Postgres means replacing the server bodies, not the platform.
* `POST /runs` is synchronous (returns when the run finishes or pauses). Fine for short tasks; a queue + polling would suit long ones.
* No rate limiting, no token revocation list, no multi-tenant isolation.
