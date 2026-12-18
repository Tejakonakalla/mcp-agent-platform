"""MCP server: SQL database access. Reads use a read-only connection; writes are a separate, approval-gated tool."""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path

from mcp.server.fastmcp import FastMCP

DB = Path(os.environ.get("DB_PATH", "demo.db")).resolve()
MAX_ROWS = 100
mcp = FastMCP("db")
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _ro() -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    c.execute("PRAGMA query_only=ON")
    return c


def _single_statement(sql: str) -> str:
    s = sql.strip().rstrip(";").strip()
    if ";" in s:
        raise ValueError("multiple statements are not allowed")
    return s


def _fmt(cur: sqlite3.Cursor) -> str:
    cols = [d[0] for d in cur.description or []]
    rows = cur.fetchmany(MAX_ROWS + 1)
    trunc = len(rows) > MAX_ROWS
    rows = rows[:MAX_ROWS]
    lines = [" | ".join(cols)] + [" | ".join(str(v) for v in r) for r in rows]
    if trunc:
        lines.append(f"... truncated at {MAX_ROWS} rows")
    return "\n".join(lines) if rows else "(0 rows) columns: " + ", ".join(cols)


@mcp.tool()
def list_tables() -> str:
    """List tables in the database."""
    with _ro() as c:
        return "\n".join(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1"))


@mcp.tool()
def describe_table(table: str) -> str:
    """Show columns and row count of a table."""
    if not _IDENT.match(table):
        raise ValueError("invalid table name")
    with _ro() as c:
        cols = c.execute(f"PRAGMA table_info({table})").fetchall()
        if not cols:
            raise ValueError(f"no such table: {table}")
        n = c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    return f"{table} ({n} rows)\n" + "\n".join(f"- {c[1]} {c[2]}" for c in cols)


@mcp.tool()
def query_readonly(sql: str) -> str:
    """Run ONE read-only SELECT/WITH query (max 100 rows)."""
    s = _single_statement(sql)
    if not re.match(r"^(select|with)\b", s, re.I):
        raise ValueError("only SELECT/WITH queries are allowed")
    with _ro() as c:  # mode=ro + query_only: writes fail even if the regex were bypassed
        return _fmt(c.execute(s))


@mcp.tool()
def execute_sql(sql: str) -> str:
    """Run ONE data-modifying statement (INSERT/UPDATE/DELETE). WRITE operation: requires approval by policy."""
    s = _single_statement(sql)
    if not re.match(r"^(insert|update|delete)\b", s, re.I):
        raise ValueError("only INSERT/UPDATE/DELETE are allowed (no DDL)")
    with sqlite3.connect(str(DB)) as c:
        cur = c.execute(s)
        return f"ok, {cur.rowcount} row(s) affected"


if __name__ == "__main__":
    mcp.run("stdio")
