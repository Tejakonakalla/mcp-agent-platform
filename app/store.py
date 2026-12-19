"""SQLite persistence: users, runs, approvals and an append-only audit log."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, role TEXT NOT NULL, disabled INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, username TEXT NOT NULL, role TEXT NOT NULL, task TEXT NOT NULL,
  status TEXT NOT NULL, answer TEXT, usage TEXT, calls TEXT, error TEXT, created REAL, updated REAL);
CREATE TABLE IF NOT EXISTS approvals (
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL, requested_by TEXT NOT NULL, tool TEXT NOT NULL,
  args TEXT NOT NULL, status TEXT NOT NULL, decided_by TEXT, reason TEXT, created REAL, decided REAL);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, actor TEXT, run_id TEXT,
  event TEXT NOT NULL, detail TEXT);
"""


class Store:
    def __init__(self, path: Path):
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)

    def _q(self, sql: str, params: tuple = ()) -> list[dict]:
        with self._lock:
            cur = self._db.execute(sql, params)
            rows = [dict(r) for r in cur.fetchall()]
            self._db.commit()
            return rows

    # users
    def upsert_user(self, username: str, password_hash: str, role: str) -> None:
        self._q("INSERT INTO users(username,password_hash,role) VALUES(?,?,?) "
                "ON CONFLICT(username) DO UPDATE SET password_hash=excluded.password_hash, role=excluded.role",
                (username, password_hash, role))

    def get_user(self, username: str) -> dict | None:
        r = self._q("SELECT * FROM users WHERE username=?", (username,))
        return r[0] if r else None

    # runs
    def create_run(self, username: str, role: str, task: str) -> str:
        rid = uuid.uuid4().hex[:16]
        now = time.time()
        self._q("INSERT INTO runs(id,username,role,task,status,created,updated) VALUES(?,?,?,?,?,?,?)",
                (rid, username, role, task, "running", now, now))
        return rid

    def update_run(self, rid: str, **f: Any) -> None:
        for k in ("usage", "calls"):
            if k in f and not isinstance(f[k], str):
                f[k] = json.dumps(f[k])
        f["updated"] = time.time()
        cols = ", ".join(f"{k}=?" for k in f)
        self._q(f"UPDATE runs SET {cols} WHERE id=?", (*f.values(), rid))

    def get_run(self, rid: str) -> dict | None:
        r = self._q("SELECT * FROM runs WHERE id=?", (rid,))
        return self._decode_run(r[0]) if r else None

    def list_runs(self, username: str | None = None, status: str | None = None, limit: int = 50) -> list[dict]:
        sql, p = "SELECT * FROM runs WHERE 1=1", []
        if username:
            sql += " AND username=?"; p.append(username)
        if status:
            sql += " AND status=?"; p.append(status)
        sql += " ORDER BY created DESC LIMIT ?"; p.append(limit)
        return [self._decode_run(r) for r in self._q(sql, tuple(p))]

    @staticmethod
    def _decode_run(r: dict) -> dict:
        for k in ("usage", "calls"):
            r[k] = json.loads(r[k]) if r.get(k) else None
        return r

    # approvals
    def create_approval(self, run_id: str, requested_by: str, tool: str, args: dict) -> str:
        aid = uuid.uuid4().hex[:16]
        self._q("INSERT INTO approvals(id,run_id,requested_by,tool,args,status,created) VALUES(?,?,?,?,?,?,?)",
                (aid, run_id, requested_by, tool, json.dumps(args), "pending", time.time()))
        return aid

    def get_approval(self, aid: str) -> dict | None:
        r = self._q("SELECT * FROM approvals WHERE id=?", (aid,))
        return self._decode_approval(r[0]) if r else None

    def pending_approval_for_run(self, run_id: str) -> dict | None:
        r = self._q("SELECT * FROM approvals WHERE run_id=? AND status='pending'", (run_id,))
        return self._decode_approval(r[0]) if r else None

    def list_approvals(self, status: str | None = None) -> list[dict]:
        if status:
            rows = self._q("SELECT * FROM approvals WHERE status=? ORDER BY created", (status,))
        else:
            rows = self._q("SELECT * FROM approvals ORDER BY created DESC LIMIT 200")
        return [self._decode_approval(r) for r in rows]

    def decide_approval(self, aid: str, status: str, decided_by: str, reason: str | None) -> bool:
        """Atomic: only a still-pending approval can be decided (no double-decide races)."""
        with self._lock:
            cur = self._db.execute(
                "UPDATE approvals SET status=?, decided_by=?, reason=?, decided=? WHERE id=? AND status='pending'",
                (status, decided_by, reason, time.time(), aid))
            self._db.commit()
            return cur.rowcount == 1

    @staticmethod
    def _decode_approval(r: dict) -> dict:
        r["args"] = json.loads(r["args"])
        return r

    # audit
    def audit(self, event: str, actor: str | None = None, run_id: str | None = None, **detail: Any) -> None:
        self._q("INSERT INTO audit(ts,actor,run_id,event,detail) VALUES(?,?,?,?,?)",
                (time.time(), actor, run_id, event, json.dumps(detail, default=str)))

    def list_audit(self, run_id: str | None = None, limit: int = 200) -> list[dict]:
        if run_id:
            rows = self._q("SELECT * FROM audit WHERE run_id=? ORDER BY id DESC LIMIT ?", (run_id, limit))
        else:
            rows = self._q("SELECT * FROM audit ORDER BY id DESC LIMIT ?", (limit,))
        for r in rows:
            r["detail"] = json.loads(r["detail"]) if r["detail"] else {}
        return rows
