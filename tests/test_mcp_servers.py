"""Servers are security boundaries too: test them directly (in-process), independent of policy."""
import importlib
import json

import pytest


def load(module, monkeypatch, **env):
    for k, v in env.items():
        monkeypatch.setenv(k, str(v))
    m = importlib.import_module(module)
    return importlib.reload(m)


@pytest.fixture
def code(settings, monkeypatch):
    return load("app.mcp_servers.code_server", monkeypatch, WORKSPACE_ROOT=settings.workspace_root)


@pytest.fixture
def db(settings, monkeypatch):
    return load("app.mcp_servers.db_server", monkeypatch, DB_PATH=settings.demo_db)


@pytest.fixture
def mon(settings, monkeypatch):
    return load("app.mcp_servers.monitor_server", monkeypatch, MONITOR_STATE=settings.monitor_state)


def test_code_path_traversal_blocked(code):
    for bad in ("../../etc/passwd", "/etc/passwd", "src/../../x"):
        with pytest.raises(ValueError):
            code.read_file(bad)
        with pytest.raises(ValueError):
            code.write_file(bad, "x")


def test_code_symlink_escape_blocked(code, tmp_path):
    (code.ROOT / "evil").symlink_to(tmp_path)
    with pytest.raises(ValueError):
        code.read_file("evil/anything")


def test_code_read_search_git(code):
    assert "charge" in code.read_file("src/payments.py")
    assert "idempotency" in code.search_code("idempotency")
    assert "Initial commit" in code.git_log(5)
    assert ".git/" not in code.list_files()


def test_code_refuses_git_dir_write(code):
    with pytest.raises(ValueError):
        code.write_file(".git/config", "x")


def test_db_readonly_blocks_writes_and_multi_statement(db):
    assert "customers" in db.list_tables()
    assert "Acme" in db.query_readonly("SELECT name FROM customers")
    for bad in ("DELETE FROM customers", "SELECT 1; DROP TABLE orders", "PRAGMA writable_schema=1", "UPDATE orders SET status='x'"):
        with pytest.raises(Exception):
            db.query_readonly(bad)
    assert "6" in db.describe_table("orders")


def test_db_identifier_injection_blocked(db):
    with pytest.raises(ValueError):
        db.describe_table("orders; DROP TABLE orders")


def test_db_execute_rejects_ddl(db):
    with pytest.raises(ValueError):
        db.execute_sql("DROP TABLE orders")
    assert "1 row" in db.execute_sql("UPDATE orders SET status='paid' WHERE id=6")


def test_monitor_restart_mutates_state(mon, settings):
    assert "degraded" in mon.get_service_status("payments")
    mon.restart_service("payments")
    assert json.loads(settings.monitor_state.read_text())["services"]["payments"]["status"] == "healthy"
    with pytest.raises(ValueError):
        mon.get_service_status("nope")
