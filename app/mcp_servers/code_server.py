"""MCP server: source-code access, sandboxed to WORKSPACE_ROOT (defence in depth; policy is enforced upstream too)."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from mcp.server.fastmcp import FastMCP

ROOT = Path(os.environ.get("WORKSPACE_ROOT", ".")).resolve()
MAX_READ = 64_000
MAX_WRITE = 64_000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv"}
mcp = FastMCP("code")


def _safe(rel: str) -> Path:
    """Resolve rel under ROOT; reject traversal and symlink escapes."""
    p = (ROOT / rel).resolve()
    if p != ROOT and ROOT not in p.parents:
        raise ValueError("path escapes the workspace")
    return p


@mcp.tool()
def list_files(path: str = ".", max_entries: int = 200) -> str:
    """List files and directories under a workspace-relative path."""
    base = _safe(path)
    if not base.is_dir():
        raise ValueError(f"not a directory: {path}")
    out = []
    for p in sorted(base.rglob("*")):
        if any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        out.append(str(p.relative_to(ROOT)) + ("/" if p.is_dir() else ""))
        if len(out) >= max_entries:
            break
    return "\n".join(out) or "(empty)"


@mcp.tool()
def read_file(path: str) -> str:
    """Read a text file from the workspace (max 64KB)."""
    p = _safe(path)
    if not p.is_file():
        raise ValueError(f"no such file: {path}")
    data = p.read_bytes()[:MAX_READ]
    return data.decode("utf-8", errors="replace")


@mcp.tool()
def search_code(pattern: str, path: str = ".", max_results: int = 50) -> str:
    """Regex search across workspace files. Returns 'file:line: text' matches."""
    rx = re.compile(pattern)
    hits = []
    for p in sorted(_safe(path).rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        try:
            for i, line in enumerate(p.read_text("utf-8").splitlines(), 1):
                if rx.search(line):
                    hits.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
                    if len(hits) >= max_results:
                        return "\n".join(hits)
        except (UnicodeDecodeError, OSError):
            continue
    return "\n".join(hits) or "no matches"


@mcp.tool()
def git_log(max_commits: int = 10) -> str:
    """Show recent git commits (hash, author, subject) of the workspace repository."""
    n = max(1, min(int(max_commits), 50))
    r = subprocess.run(["git", "-C", str(ROOT), "log", f"-n{n}", "--pretty=%h %an %s"],
                       capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "git log failed")
    return r.stdout.strip() or "(no commits)"


@mcp.tool()
def write_file(path: str, content: str) -> str:
    """Create or overwrite a file in the workspace. WRITE operation: requires approval by policy."""
    if len(content) > MAX_WRITE:
        raise ValueError("content too large")
    p = _safe(path)
    if ".git" in p.relative_to(ROOT).parts:
        raise ValueError("refusing to write inside .git")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, "utf-8")
    return f"wrote {len(content)} bytes to {p.relative_to(ROOT)}"


if __name__ == "__main__":
    mcp.run("stdio")
