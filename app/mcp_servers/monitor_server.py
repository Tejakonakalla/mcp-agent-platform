"""MCP server: monitoring/ops. Backed by a JSON state file so actions are observable (simulated infrastructure)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from mcp.server.fastmcp import FastMCP

STATE = Path(os.environ.get("MONITOR_STATE", "monitoring.json"))
mcp = FastMCP("monitor")


def _load() -> dict:
    return json.loads(STATE.read_text())


def _save(s: dict) -> None:
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(s, indent=2))
    tmp.replace(STATE)


def _svc(s: dict, name: str) -> dict:
    if name not in s["services"]:
        raise ValueError(f"unknown service '{name}'. known: {', '.join(s['services'])}")
    return s["services"][name]


@mcp.tool()
def list_services() -> str:
    """List monitored services with their health."""
    s = _load()
    return "\n".join(f"{n}: {v['status']}" for n, v in s["services"].items())


@mcp.tool()
def get_service_status(service: str) -> str:
    """Get status, version, replicas and restart count of a service."""
    v = _svc(_load(), service)
    return f"{service}: status={v['status']} version={v['version']} replicas={v['replicas']} restarts={v['restarts']}"


@mcp.tool()
def query_metrics(service: str, metric: str = "error_rate", minutes: int = 15) -> str:
    """Return recent samples for a metric (error_rate, latency_p95_ms, cpu_pct)."""
    v = _svc(_load(), service)
    series = v["metrics"].get(metric)
    if series is None:
        raise ValueError(f"unknown metric '{metric}'. known: {', '.join(v['metrics'])}")
    pts = series[-max(1, min(int(minutes), len(series))):]
    return f"{service} {metric} last {len(pts)} samples: {pts} (avg={sum(pts)/len(pts):.2f}, max={max(pts)})"


@mcp.tool()
def get_recent_alerts(severity: str = "") -> str:
    """List recent alerts, optionally filtered by severity (critical, warning, info)."""
    alerts = [a for a in _load()["alerts"] if not severity or a["severity"] == severity]
    return "\n".join(f"{a['id']} [{a['severity']}] {a['service']}: {a['message']} (acked={a['acked']})"
                     for a in alerts) or "no alerts"


@mcp.tool()
def acknowledge_alert(alert_id: str) -> str:
    """Acknowledge an alert."""
    s = _load()
    for a in s["alerts"]:
        if a["id"] == alert_id:
            a["acked"] = True
            _save(s)
            return f"acknowledged {alert_id}"
    raise ValueError(f"unknown alert '{alert_id}'")


@mcp.tool()
def restart_service(service: str) -> str:
    """Restart a service (disruptive). WRITE operation: requires approval by policy."""
    s = _load()
    v = _svc(s, service)
    v["restarts"] += 1
    v["status"] = "healthy"
    v["last_restart"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    _save(s)
    return f"restarted {service}; now {v['status']} (restarts={v['restarts']})"


if __name__ == "__main__":
    mcp.run("stdio")
