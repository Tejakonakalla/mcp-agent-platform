"""Prometheus metrics. Exposed at /metrics by the API; also read by the eval harness."""
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

REGISTRY = CollectorRegistry()
TOOL_CALLS = Counter("agent_tool_calls_total", "Tool calls by outcome", ["tool", "outcome"], registry=REGISTRY)
TOOL_LATENCY = Histogram("agent_tool_latency_seconds", "MCP tool call latency", ["tool"], registry=REGISTRY,
                         buckets=(.01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 20))
RUNS = Counter("agent_runs_total", "Agent runs by final status", ["status"], registry=REGISTRY)
RUN_LATENCY = Histogram("agent_run_latency_seconds", "End-to-end run latency (excludes time waiting for approval)",
                        registry=REGISTRY, buckets=(.1, .25, .5, 1, 2.5, 5, 10, 30, 60, 120))
TOKENS = Counter("agent_llm_tokens_total", "LLM tokens", ["kind"], registry=REGISTRY)
APPROVALS = Counter("agent_approvals_total", "Approval decisions", ["decision"], registry=REGISTRY)
POLICY = Counter("agent_policy_decisions_total", "Policy decisions", ["effect"], registry=REGISTRY)
RECONNECTS = Counter("mcp_reconnects_total", "MCP server reconnects", ["server"], registry=REGISTRY)
SERVERS_UP = Gauge("mcp_servers_up", "Connected MCP servers", registry=REGISTRY)
