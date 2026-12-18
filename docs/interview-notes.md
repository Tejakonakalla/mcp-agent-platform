# Interview notes (honest version)

## 30-second pitch
"I built an agent platform where the LLM is treated as untrusted. It talks to three MCP servers (code, database, monitoring) through LangGraph. Every proposed tool call goes through an RBAC policy engine, default deny, outside the model. Risky calls pause for a human approval that someone else must give, and the state is checkpointed so it survives restarts. An eval harness scores task completion, tool-selection accuracy, latency and tokens, and can gate CI."

## Likely questions
**Why MCP instead of plain function calling?** Standard discovery and transport: the agent doesn't hardcode tools; it lists them at runtime, and a tool server can be reused by any MCP client. Cost: an extra process boundary to supervise (hence reconnect/retry).

**How do you stop prompt injection from causing damage?** I assume it will succeed against the model. So the control is not the prompt: authorization is a graph node using the user's role, destructive tools need approval by a different human, and the servers enforce their own limits (read-only DB connection, path confinement). I have a test where a compromised LLM tries `DELETE FROM orders` and gets denied.

**Why `interrupt()` for approvals?** The graph checkpoints and stops; nothing holds a thread open. The approval can come hours later, even after a restart (tested: new process, same files). Gotcha: the node re-runs from the top on resume, so it must be side-effect free; the approval row is created by the service, not inside the node.

**What happens if an MCP server dies?** Transport failures/timeouts → backoff, reconnect the server, retry (test SIGKILLs the process). Tool-level errors are *not* retried; they're returned to the model as observations. If it still fails, the run records an error observation instead of crashing.

**How do you evaluate an agent?** Fixed cases with expected (tool, outcome) sequences, including negative cases (must be denied) and tool-error cases. Metrics: completion, exact tool-set accuracy plus precision/recall, p50/p95 latency excluding human wait, tokens, and policy violations (must be 0). I validated the harness itself with a deliberately bad planner.

**What are the weaknesses?** The committed 100% result comes from a mock router and only proves the plumbing — the real number needs a real model. Single-replica SQLite. Password-flow OAuth2 rather than a real IdP. K8s manifests not yet run on a cluster.

## Don't claim
* Real LangSmith dashboards or Ollama benchmark numbers until you've run them.
* Production Kubernetes deployment until you've applied the manifests.
