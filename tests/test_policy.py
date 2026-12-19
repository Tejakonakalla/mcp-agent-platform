from pathlib import Path

from app.auth.policy import ALLOW, APPROVAL, DENY, PolicyEngine
from app.config import ROOT

P = PolicyEngine.from_file(ROOT / "app/auth/policy.json")


def test_default_deny_for_unknown_tool_and_role():
    assert P.decide("viewer", "weird.tool").effect == DENY
    assert P.decide("nobody", "code.read_file").effect == DENY


def test_viewer_is_read_only():
    assert P.decide("viewer", "code.read_file").effect == ALLOW
    for t in ("code.write_file", "db.execute_sql", "monitor.restart_service", "db.query_readonly"):
        assert P.decide("viewer", t).effect == DENY


def test_write_tools_need_approval():
    assert P.decide("developer", "code.write_file").effect == APPROVAL
    assert P.decide("sre", "monitor.restart_service").effect == APPROVAL
    assert P.decide("admin", "db.execute_sql").effect == APPROVAL


def test_deny_beats_allow():
    assert P.decide("developer", "db.execute_sql").effect == DENY


def test_separation_of_duties_and_scope():
    assert not P.can_approve("admin", "monitor.restart_service", "dave", "dave")[0]       # self-approval
    assert not P.can_approve("developer", "monitor.restart_service", "carol", "bob")[0]   # out of scope
    assert not P.can_approve("viewer", "code.write_file", "bob", "alice")[0]
    assert P.can_approve("admin", "monitor.restart_service", "carol", "dave")[0]
    assert P.can_approve("developer", "code.write_file", "alice", "bob")[0]
