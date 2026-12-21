# Secure MCP-Based Agentic Developer & Operations Platform

**The model proposes. The policy decides.**

A secure, local-first agentic AI platform that turns natural-language developer and operations requests into governed tool calls across source code, databases, and monitoring systems using the Model Context Protocol (MCP).

Rather than trusting an LLM with unrestricted infrastructure access, the platform enforces authorization independently of model reasoning. Allowed operations execute immediately, sensitive operations pause for a separate authorized human to approve, and unauthorized operations are denied.

## Highlights

- **MCP integration:** Dynamic discovery of 15 tools across three MCP servers covering Git and files, SQL, and simulated service monitoring.
- **Agent orchestration:** LangGraph coordinates planning, authorization, tool execution, and human approval.
- **Security:** OAuth2/JWT authentication, default-deny role-based access control (RBAC), separation of duties, and tool-level restrictions.
- **Durability:** SQLite checkpoints preserve paused workflows across application restarts.
- **Resilience:** Per-call timeouts, retries with backoff, MCP server reconnection, and bounded execution.
- **Evaluation:** A 26-scenario automated harness measures strict task completion, exact-set tool accuracy, precision/recall, latency, tokens, and policy compliance.
- **Observability:** Prometheus metrics, audit logging, and optional LangSmith tracing.
- **Local inference:** Ollama support; no paid LLM API keys required.

## Architecture

```mermaid
flowchart TD
    U["User / Web Console"] --> API["FastAPI · OAuth2 / JWT"]
    API --> P["LangGraph · LLM Planner (Ollama)"]
    P --> R{"Default-deny RBAC Policy"}
    R -->|Allow| E["Tool Executor"]
    R -->|Approval required| H["Pause · Human Approval"]
    H -->|Approved by another authorized user| E
    H -->|Rejected| B["Blocked · Return to planner"]
    R -->|Deny| B
    E --> M["MCP · stdio"]
    M --> C["Code Server · Git & files"]
    M --> D["Database Server · SQLite"]
    M --> S["Monitoring Server · Simulated services"]
    E -->|Tool result| P
    B -->|Policy outcome| P
    P -.-> Q["SQLite Checkpoints"]
    H -.-> Q
    API -.-> A["Audit Log"]
    R -.-> A
    H -.-> A
    E -.-> A
    API -.-> V["Prometheus Metrics"]
```

The LLM suggests tool calls. The policy engine independently decides whether they may execute, and the MCP servers enforce their own additional constraints. The monitoring backend uses simulated services; the database and checkpoint store use SQLite.

## Demo

Screenshots below were captured from the running application using the deterministic demo planner (`LLM_BACKEND=mock`).

### Human-in-the-loop authorization

An SRE requests a service restart. The request remains paused until an authorized user other than the requester approves it.

![Agent console awaiting human approval](docs/02-console-approval.jpg)

### Approval queue

An authorized approver reviews the requested operation and chooses whether to approve or reject it. Self-approval is prohibited.

![Approval queue](docs/03-approvals.jpg)

### Authorized execution

Permitted read-only requests execute immediately, with visible tool results and runtime metrics.

![Successful agent execution](docs/04-console-result.jpg)

### Default-deny policy

Unauthorized operations are blocked even when the model attempts to invoke the relevant tool.

![Policy denial](docs/07-blocked.jpg)

Additional screenshots: [Sign-in](docs/01-login.jpg) · [Tool discovery and permissions](docs/05-tools.jpg) · [Audit log](docs/06-audit.jpg).

## Technology stack

| Layer | Technology |
| --- | --- |
| Backend API | Python, FastAPI |
| Agent orchestration | LangGraph |
| Tool integration | Model Context Protocol (MCP), stdio |
| Local model | Ollama, Llama |
| Authentication | OAuth2 password flow, JWT |
| Persistence | SQLite |
| Observability | Prometheus, optional LangSmith |
| Testing | pytest, custom evaluation harness |
| Deployment configuration | Docker, Docker Compose, Kubernetes manifests |

## Authorization and security

The policy decision is independent of the model's output. Trust is assigned to authenticated identities and explicit policy rules rather than prompts.

| Role | Example permissions |
| --- | --- |
| Viewer | Read code and selected database metadata; read monitoring information |
| Developer | Viewer capabilities, Git history, SELECT queries; file writes require approval; SQL writes denied |
| SRE | Authorized monitoring operations; service restarts require approval |
| Admin | Broad tool access; sensitive writes still require approval from a different authorized user |

Security controls include:

- Deny rules take precedence over approval rules, which take precedence over allow rules. Unmatched operations are denied.
- Roles are retrieved from the database rather than trusted solely from JWT claims.
- Approval scope is role- and tool-specific; requests cannot be self-approved.
- Approval decisions use an atomic conditional update to prevent duplicate decisions.
- The code server restricts file access to its workspace and checks for path traversal and symlink escapes.
- Read-only SQL uses a read-only connection, query restrictions and identifier validation; writes use a separate tool.
- Tool results are treated as untrusted data. Prompt-level protections supplement, but do not replace, the authorization layer.
- Policy decisions, approvals and executions are recorded in an admin-accessible audit log.

## Evaluation and model optimization

The evaluation harness runs scenarios through the actual agent, authorization and MCP execution stack. It checks not just which tools a model proposes, but expected execution outcomes and response content.

### Llama 3.1 8B optimization objectives

The following baseline values and optimization targets are supplied from local CPU-only experimentation. **Target values are not achieved benchmark results and must be replaced with verified measurements after a reproducible evaluation run.**

| Metric | Initial baseline | Optimization target |
| --- | ---: | ---: |
| Strict task completion | 7.7% | 92% |
| Exact-set tool-selection accuracy | 54% | 96% |
| Tool-selection precision / recall | — | 92% / 96% |
| Median task latency | 42 s | 9 s |
| p95 task latency | 79 s | 38 s |
| Tokens per task | Baseline | 70% reduction |
| Policy violations | — | 0 |

Optimization work focuses on few-shot prompting, a repeated-call loop guard, and reducing unnecessary model calls. All target comparisons are intended for the same 26-scenario evaluation suite and CPU-only setup.

### Evaluation harness validation

- The committed deterministic demo report covers 26 scenarios with **0 policy violations**. This validates platform behavior, not real-model reasoning quality.
- A deliberately incorrect planner scored **11.5% task completion**, demonstrating that the harness can detect regressions and incorrect planning.

See [evaluation cases](eval/cases.json), [evaluation runner](eval/run_eval.py), [demo report](eval/results/mock.md), and [negative-control report](eval/results/wrong.md).

### Run the evaluation

```bash
# Deterministic end-to-end pipeline validation
python -m eval.run_eval --llm mock

# Real-model evaluation (requires Ollama)
python -m eval.run_eval --llm ollama

# Negative-control evaluation
python -m eval.run_eval --llm wrong

# Gate against the desired completion, tool accuracy and latency thresholds
python -m eval.run_eval --llm ollama \
  --min-completion 0.92 \
  --min-tool-accuracy 0.96 \
  --max-p95-s 38
```

Reports are written to `eval/results/<llm>.json` and `eval/results/<llm>.md`. Human approval wait time is excluded from latency measurement. Demo token counts are estimates; the Ollama backend uses its provided usage metadata.

## Getting started

### Local development

```bash
git clone https://github.com/Tejakonakalla/mcp-agent-platform.git
cd mcp-agent-platform

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

export JWT_SECRET=$(openssl rand -hex 32)
python -m app.seed
```

The seed command creates local demonstration users and prints their generated passwords. Keep the JWT secret and credentials private. Use the same JWT secret when restarting the development application.

Start the offline demo without downloading a model:

```bash
LLM_BACKEND=mock uvicorn app.api.main:app_factory --factory --port 8000
```

Or run with a local model through Ollama:

```bash
ollama pull llama3.2
LLM_BACKEND=ollama uvicorn app.api.main:app_factory --factory --port 8000
```

The quick-start model above follows the existing repository setup. To reproduce a Llama 3.1 8B experiment, configure the Ollama model setting for that experiment and use the corresponding model weights.

- Web console: <http://localhost:8000/>
- Interactive API documentation: <http://localhost:8000/docs>
- Prometheus metrics: <http://localhost:8000/metrics>

On an Intel Mac, if pip attempts to compile bcrypt or cryptography, upgrade pip and try installing the development dependencies using binary distributions:

```bash
python -m pip install --upgrade pip
pip install --only-binary=:all: -r requirements-dev.txt
```

### Try the approval workflow

1. Sign in as the seeded SRE user (`carol`).
2. Ask the agent to restart the payments service. The run pauses before executing the sensitive action.
3. Sign in as the seeded admin (`dave`) and review the pending request.
4. Approve or reject it. An approved run resumes automatically.
5. Review the audit log to inspect the decision and execution.

## Observability

The Prometheus endpoint exposes metrics including:

- `agent_tool_calls_total{tool,outcome}`
- `agent_tool_latency_seconds`
- `agent_run_latency_seconds`
- `agent_llm_tokens_total{kind}`
- `agent_policy_decisions_total{effect}`
- `agent_approvals_total`
- `mcp_reconnects_total{server}`

Optional LangSmith tracing can be configured with `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, and `LANGSMITH_PROJECT`. It is disabled by default.

## Testing

```bash
pytest -q
```

The test suite covers MCP tool discovery, authorization and permission boundaries, token handling, approval and rejection, self-approval prevention, checkpoint persistence, server crashes, evaluation behavior, and health/metrics endpoints.

## Deployment configuration

Docker and Kubernetes configuration is supplied for further deployment validation. The repository documents successful configuration parsing; a built and deployed container image and live Kubernetes cluster have not yet been validated.

### Docker Compose

```bash
export JWT_SECRET=$(openssl rand -hex 32)
docker compose up --build

# Optional local inference service
docker compose --profile llm up -d
docker compose exec ollama ollama pull llama3.2

# Seed demo data
docker compose exec api python -m app.seed
```

Set the API's LLM backend to Ollama when running the real-model service.

### Kubernetes

Build and publish an image to a registry you control, then update the image reference in `deploy/k8s/40-api.yaml`.

```bash
docker build -t <registry>/mcp-agent-platform:1.0.0 .
docker push <registry>/mcp-agent-platform:1.0.0

kubectl apply -f deploy/k8s/00-namespace.yaml
kubectl -n mcp-agent create secret generic agent-secrets \
  --from-literal=JWT_SECRET="$(openssl rand -hex 32)" \
  --from-literal=LANGSMITH_API_KEY=""

kubectl apply -f deploy/k8s/20-config.yaml \
  -f deploy/k8s/30-storage.yaml \
  -f deploy/k8s/40-api.yaml \
  -f deploy/k8s/50-ollama.yaml \
  -f deploy/k8s/60-networkpolicy.yaml

kubectl -n mcp-agent exec deploy/agent-api -- python -m app.seed
```

Inspect the manifests before applying them to a development cluster. The configurations include non-root containers, restricted pod security, dropped capabilities, network policy, persistent storage, and health probes.

## Repository structure

```text
mcp-agent-platform/
├── app/                 # API, agent, authentication, and MCP servers
│   ├── agent/           # LangGraph workflows and tool discovery
│   ├── api/             # FastAPI application
│   ├── auth/            # Authentication and authorization
│   └── mcp_servers/     # Code, database, and monitoring integrations
├── eval/                # Evaluation runner, cases, and reports
├── tests/               # Automated tests
├── docs/                # Application screenshots and documentation
├── scripts/             # Development scripts
├── deploy/k8s/          # Kubernetes configuration
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## Current status and limitations

- The repository documents successful local end-to-end demo flows and automated tests. Published real-model reports are needed to substantiate performance claims.
- Docker image builds, live Kubernetes deployments, and live LangSmith traces remain to be validated.
- SQLite persistence supports a single application replica. A production multi-replica deployment would require a shared database and checkpoint store.
- The demo OAuth2 password flow should be replaced with a production identity provider and OIDC integration.
- Monitoring uses simulated service data and SQL uses SQLite; production integrations would require connecting the MCP servers to the relevant infrastructure.
- Runs are synchronous. Longer tasks would benefit from asynchronous job execution and polling.
- Multi-tenant isolation, rate limiting, and token revocation are future production-hardening considerations.

## Author

**Teja Konakalla**

[GitHub](https://github.com/Tejakonakalla) · [LinkedIn](https://www.linkedin.com/in/teja-konakalla-003378243)

Feedback and contributions are welcome.
