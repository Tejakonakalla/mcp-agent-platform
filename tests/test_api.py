import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.seed import seed_users
from app.store import Store
from tests.conftest import PW


@pytest.fixture
def client(settings):
    seed_users(Store(settings.app_db), PW)
    with TestClient(create_app(settings)) as c:
        yield c


def login(c, user, pw=PW):
    r = c.post("/auth/token", data={"username": user, "password": pw})
    return r


def H(c, user):
    return {"Authorization": f"Bearer {login(c, user).json()['access_token']}"}


def test_auth_required_and_bad_credentials(client):
    assert client.get("/me").status_code == 401
    assert client.post("/runs", json={"task": "list services"}).status_code == 401
    assert login(client, "alice", "wrong").status_code == 401
    assert login(client, "ghost").status_code == 401
    assert client.get("/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_forged_token_rejected(client, settings):
    import jwt, time
    forged = jwt.encode({"sub": "dave", "role": "admin", "iss": "mcp-agent-platform", "exp": int(time.time()) + 600}, "wrong-secret", algorithm="HS256")
    assert client.get("/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401


def test_role_comes_from_db_not_token(client, settings):
    import jwt, time
    tok = jwt.encode({"sub": "alice", "role": "admin", "iss": "mcp-agent-platform", "exp": int(time.time()) + 600}, settings.jwt_secret, algorithm="HS256")
    assert client.get("/me", headers={"Authorization": f"Bearer {tok}"}).json()["role"] == "viewer"


def test_tools_listing_reflects_role(client):
    t = {x["name"]: x["policy"] for x in client.get("/tools", headers=H(client, "alice")).json()}
    assert t["code.read_file"] == "allow" and t["monitor.restart_service"] == "deny"
    t = {x["name"]: x["policy"] for x in client.get("/tools", headers=H(client, "carol")).json()}
    assert t["monitor.restart_service"] == "approval"


def test_full_approval_flow_over_http(client):
    carol, dave, alice = H(client, "carol"), H(client, "dave"), H(client, "alice")
    run = client.post("/runs", json={"task": "restart the payments service"}, headers=carol).json()
    assert run["status"] == "awaiting_approval"
    assert client.get("/approvals", headers=carol).json() == []        # cannot see/approve own
    pend = client.get("/approvals", headers=dave).json()
    assert len(pend) == 1
    aid = pend[0]["id"]
    assert client.post(f"/approvals/{aid}/decision", json={"approve": True}, headers=carol).status_code == 403
    assert client.post(f"/approvals/{aid}/decision", json={"approve": True}, headers=alice).status_code == 403
    done = client.post(f"/approvals/{aid}/decision", json={"approve": True, "reason": "ok"}, headers=dave)
    assert done.status_code == 200 and done.json()["status"] == "completed"
    assert client.post(f"/approvals/{aid}/decision", json={"approve": True}, headers=dave).status_code == 409


def test_run_visibility_and_audit_access(client):
    run = client.post("/runs", json={"task": "list the services"}, headers=H(client, "alice")).json()
    assert client.get(f"/runs/{run['id']}", headers=H(client, "alice")).status_code == 200
    assert client.get(f"/runs/{run['id']}", headers=H(client, "bob")).status_code == 404     # other user's run
    assert client.get(f"/runs/{run['id']}", headers=H(client, "dave")).status_code == 200    # admin
    assert client.get("/audit", headers=H(client, "alice")).status_code == 403
    assert len(client.get("/audit", headers=H(client, "dave")).json()) > 0


def test_health_and_metrics(client):
    assert client.get("/health").json()["status"] == "ok"
    client.post("/runs", json={"task": "list the services"}, headers=H(client, "alice"))
    m = client.get("/metrics").text
    assert "agent_tool_calls_total" in m and "agent_llm_tokens_total" in m


def test_input_validation(client):
    assert client.post("/runs", json={"task": "x"}, headers=H(client, "alice")).status_code == 422


def test_ui_is_served(client):
    r = client.get("/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "Secure MCP Agent Platform" in r.text
