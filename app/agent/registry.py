"""MCP client registry: supervises stdio MCP servers, discovers tools dynamically, retries and reconnects."""
from __future__ import annotations

import asyncio
import logging
import sys
import time
from dataclasses import dataclass, field
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app import telemetry as tm
from app.config import ROOT, Settings

log = logging.getLogger("registry")


@dataclass
class ToolInfo:
    name: str                # qualified: "<server>.<tool>"
    description: str
    schema: dict


@dataclass
class ToolResult:
    text: str
    is_error: bool
    attempts: int = 1
    latency_s: float = 0.0


class ServerConnection:
    """One MCP server. The session lives inside a dedicated task so connect/close happen in the same task."""

    def __init__(self, name: str, module: str, env: dict[str, str]):
        self.name = name
        self.params = StdioServerParameters(command=sys.executable, args=["-m", module], env=env, cwd=str(ROOT))
        self.tools: list[Any] = []
        self._session: ClientSession | None = None
        self._task: asyncio.Task | None = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._error: BaseException | None = None

    @property
    def alive(self) -> bool:
        return self._session is not None and self._task is not None and not self._task.done()

    async def start(self, timeout: float = 20) -> None:
        self._ready, self._stop, self._error, self._session = asyncio.Event(), asyncio.Event(), None, None
        self._task = asyncio.create_task(self._run(), name=f"mcp-{self.name}")
        await asyncio.wait_for(self._ready.wait(), timeout)
        if self._session is None:
            raise ConnectionError(f"MCP server '{self.name}' failed to start: {self._error!r}")

    async def _run(self) -> None:
        try:
            async with stdio_client(self.params) as (r, w):
                async with ClientSession(r, w) as session:
                    await session.initialize()
                    self.tools = (await session.list_tools()).tools
                    self._session = session
                    self._ready.set()
                    await self._stop.wait()
        except BaseException as e:  # noqa: BLE001 - record, then let the supervisor decide
            self._error = e
            if not isinstance(e, asyncio.CancelledError):
                log.warning("server %s stopped: %r", self.name, e)
        finally:
            self._session = None
            self._ready.set()

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, 5)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                self._task.cancel()
        self._session = None

    async def call(self, tool: str, args: dict, timeout: float):
        if not self.alive:
            raise ConnectionError(f"server '{self.name}' is not connected")
        return await asyncio.wait_for(self._session.call_tool(tool, args), timeout)  # type: ignore[union-attr]


class MCPRegistry:
    def __init__(self, settings: Settings):
        self.s = settings
        env = {"WORKSPACE_ROOT": str(settings.workspace_root), "DB_PATH": str(settings.demo_db),
               "MONITOR_STATE": str(settings.monitor_state)}
        self.conns = {
            "code": ServerConnection("code", "app.mcp_servers.code_server", env),
            "db": ServerConnection("db", "app.mcp_servers.db_server", env),
            "monitor": ServerConnection("monitor", "app.mcp_servers.monitor_server", env),
        }

    async def start(self) -> None:
        await asyncio.gather(*(c.start() for c in self.conns.values()))
        tm.SERVERS_UP.set(sum(c.alive for c in self.conns.values()))

    async def stop(self) -> None:
        await asyncio.gather(*(c.stop() for c in self.conns.values()))
        tm.SERVERS_UP.set(0)

    def tools(self) -> list[ToolInfo]:
        """Dynamic tool discovery: whatever the connected servers advertise right now."""
        return [ToolInfo(f"{n}.{t.name}", t.description or "", t.inputSchema)
                for n, c in self.conns.items() for t in c.tools]

    def has_tool(self, qualified: str) -> bool:
        return any(t.name == qualified for t in self.tools())

    def health(self) -> dict[str, bool]:
        return {n: c.alive for n, c in self.conns.items()}

    async def _reconnect(self, conn: ServerConnection) -> None:
        log.warning("reconnecting MCP server %s", conn.name)
        tm.RECONNECTS.labels(conn.name).inc()
        await conn.stop()
        await conn.start()
        tm.SERVERS_UP.set(sum(c.alive for c in self.conns.values()))

    async def call_tool(self, qualified: str, args: dict) -> ToolResult:
        """Call a tool. Transport failures/timeouts are retried with reconnect + backoff.
        A tool-level error (isError) is NOT retried: it is a valid answer the agent should see."""
        server, _, tool = qualified.partition(".")
        conn = self.conns[server]
        t0, last = time.perf_counter(), None
        for attempt in range(1, self.s.tool_retries + 2):
            try:
                res = await conn.call(tool, args, self.s.tool_timeout_s)
                text = "\n".join(getattr(c, "text", "") for c in res.content)
                return ToolResult(text, bool(res.isError), attempt, time.perf_counter() - t0)
            except Exception as e:  # noqa: BLE001 - transport-level failure
                last = e
                log.warning("call %s attempt %d failed: %r", qualified, attempt, e)
                if attempt > self.s.tool_retries:
                    break
                await asyncio.sleep(0.2 * 2 ** (attempt - 1))
                try:
                    await self._reconnect(conn)
                except Exception as re:  # noqa: BLE001
                    last = re
        raise ConnectionError(f"{qualified} failed after {self.s.tool_retries + 1} attempts: {last!r}")
