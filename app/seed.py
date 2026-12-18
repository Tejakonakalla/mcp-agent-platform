"""Create demo data: a tiny git repo, a SQL database, monitoring state, and demo users.

    python -m app.seed            # uses $DATA_DIR (default ./var)
Passwords come from $DEMO_PASSWORD or are generated randomly and printed once.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import subprocess
from pathlib import Path

from app.auth.security import hash_password
from app.config import Settings
from app.store import Store

DEMO_USERS = {"alice": "viewer", "bob": "developer", "carol": "sre", "dave": "admin"}

FILES = {
    "README.md": "# Payments service\nHandles checkout and refunds.\n",
    "src/payments.py": "import logging\n\nlogger = logging.getLogger(__name__)\n\n\ndef charge(order_id, amount_cents):\n    # TODO: add idempotency keys\n    if amount_cents <= 0:\n        raise ValueError('amount must be positive')\n    logger.info('charging order %s', order_id)\n    return {'order': order_id, 'status': 'charged'}\n",
    "src/refunds.py": "from src.payments import charge\n\n\ndef refund(order_id, amount_cents):\n    # TODO: partial refunds\n    return {'order': order_id, 'status': 'refunded', 'amount': amount_cents}\n",
    "config/settings.yaml": "timeout_seconds: 30\nretries: 3\n",
}

MONITORING = {
    "services": {
        "payments": {"status": "degraded", "version": "2.4.1", "replicas": 3, "restarts": 1,
                     "metrics": {"error_rate": [0.2, 0.3, 0.9, 3.5, 6.1, 7.4], "latency_p95_ms": [180, 190, 420, 900, 1300, 1500], "cpu_pct": [40, 42, 65, 80, 91, 93]}},
        "orders": {"status": "healthy", "version": "1.9.0", "replicas": 2, "restarts": 0,
                   "metrics": {"error_rate": [0.1, 0.1, 0.2, 0.1, 0.1, 0.1], "latency_p95_ms": [120, 118, 125, 130, 122, 119], "cpu_pct": [30, 31, 29, 33, 30, 31]}},
        "search": {"status": "healthy", "version": "3.1.2", "replicas": 4, "restarts": 2,
                   "metrics": {"error_rate": [0.0, 0.1, 0.0, 0.0, 0.1, 0.0], "latency_p95_ms": [60, 62, 58, 61, 59, 60], "cpu_pct": [55, 52, 57, 54, 56, 55]}},
    },
    "alerts": [
        {"id": "ALR-101", "severity": "critical", "service": "payments", "message": "error rate above 5% for 10m", "acked": False},
        {"id": "ALR-102", "severity": "warning", "service": "payments", "message": "p95 latency above 1s", "acked": False},
        {"id": "ALR-103", "severity": "info", "service": "search", "message": "pod restarted", "acked": True},
    ],
}


def seed_workspace(root: Path) -> None:
    if (root / ".git").exists():
        return
    for rel, content in FILES.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
    env = {**os.environ, "GIT_AUTHOR_NAME": "Dev Team", "GIT_AUTHOR_EMAIL": "dev@example.com",
           "GIT_COMMITTER_NAME": "Dev Team", "GIT_COMMITTER_EMAIL": "dev@example.com"}
    run = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True, env=env)
    run("init", "-q")
    run("add", "README.md"); run("commit", "-qm", "Initial commit")
    run("add", "src"); run("commit", "-qm", "Add payments and refunds modules")
    run("add", "-A"); run("commit", "-qm", "Add service settings")


def seed_db(path: Path) -> None:
    if path.exists():
        return
    c = sqlite3.connect(str(path))
    c.executescript("""
    CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, country TEXT);
    CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER, total_cents INTEGER, status TEXT);
    CREATE TABLE deployments(id INTEGER PRIMARY KEY, service TEXT, version TEXT, status TEXT);
    INSERT INTO customers VALUES (1,'Acme Corp','US'),(2,'Globex','DE'),(3,'Initech','US'),(4,'Umbrella','UK');
    INSERT INTO orders VALUES (1,1,12000,'paid'),(2,1,4500,'refunded'),(3,2,9900,'paid'),(4,3,15000,'pending'),
                              (5,4,2500,'paid'),(6,2,7700,'failed');
    INSERT INTO deployments VALUES (1,'payments','2.4.0','succeeded'),(2,'payments','2.4.1','succeeded'),(3,'orders','1.9.0','succeeded');
    """)
    c.commit(); c.close()


def seed_monitoring(path: Path) -> None:
    if not path.exists():
        path.write_text(json.dumps(MONITORING, indent=2))


def seed_all(s: Settings) -> None:
    seed_workspace(s.workspace_root)
    seed_db(s.demo_db)
    seed_monitoring(s.monitor_state)


def seed_users(store: Store, password: str | None = None) -> dict[str, str]:
    out = {}
    for user, role in DEMO_USERS.items():
        pw = password or secrets.token_urlsafe(9)
        store.upsert_user(user, hash_password(pw), role)
        out[user] = pw
    return out


if __name__ == "__main__":
    s = Settings()
    seed_all(s)
    pws = seed_users(Store(s.app_db), os.environ.get("DEMO_PASSWORD"))
    print("Seeded demo data in", s.data_dir)
    for u, pw in pws.items():
        print(f"  {u:6s} role={DEMO_USERS[u]:9s} password={pw}")
