"""FastAPI service: OAuth2 (password flow, JWT bearer) in front of the agent platform."""
from __future__ import annotations

from contextlib import asynccontextmanager

import jwt
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app import telemetry as tm
from app.agent.service import AgentService, ApprovalError
from app.auth.security import Principal, create_token, decode_token, verify_password
from app.config import Settings
from app.seed import seed_all

oauth2 = OAuth2PasswordBearer(tokenUrl="auth/token")


class RunRequest(BaseModel):
    task: str = Field(min_length=3, max_length=2000)


class Decision(BaseModel):
    approve: bool
    reason: str | None = Field(default=None, max_length=500)


def create_app(settings: Settings | None = None, service: AgentService | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.svc = service or AgentService(settings)
        if service is None:
            seed_all(settings)   # demo data only created if missing
        await app.state.svc.start()
        yield
        await app.state.svc.stop()

    app = FastAPI(title="Secure MCP Agent Platform", version="1.0.0", lifespan=lifespan)

    def svc() -> AgentService:
        return app.state.svc

    def current_user(token: str = Depends(oauth2)) -> Principal:
        try:
            p = decode_token(settings.jwt_secret, token)
        except jwt.PyJWTError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or expired token", {"WWW-Authenticate": "Bearer"})
        u = svc().store.get_user(p.username)
        if not u or u["disabled"]:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "unknown or disabled user")
        return Principal(u["username"], u["role"])   # role from DB, not from the token claim

    def require_admin(p: Principal = Depends(current_user)) -> Principal:
        if p.role != "admin":
            raise HTTPException(403, "admin only")
        return p

    @app.get("/", include_in_schema=False)
    def ui():
        return FileResponse(Path(__file__).resolve().parent.parent / "ui" / "index.html",
                            headers={"Cache-Control": "no-store"})

    @app.get("/health")
    def health():
        h = svc().registry.health()
        return {"status": "ok" if all(h.values()) else "degraded", "mcp_servers": h}

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(tm.REGISTRY), media_type=CONTENT_TYPE_LATEST)

    @app.post("/auth/token")
    def login(form: OAuth2PasswordRequestForm = Depends()):
        u = svc().store.get_user(form.username)
        ok = bool(u) and not u["disabled"] and verify_password(form.password, u["password_hash"])
        svc().store.audit("login_success" if ok else "login_failed", form.username)
        if not ok:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "incorrect username or password")
        tok = create_token(settings.jwt_secret, Principal(u["username"], u["role"]), settings.jwt_ttl_minutes)
        return {"access_token": tok, "token_type": "bearer"}

    @app.get("/me")
    def me(p: Principal = Depends(current_user)):
        return {"username": p.username, "role": p.role}

    @app.get("/tools")
    def tools(p: Principal = Depends(current_user)):
        """Dynamically discovered MCP tools, annotated with what THIS user's role may do."""
        return [{"name": t.name, "description": t.description, "input_schema": t.schema,
                 "policy": svc().policy.decide(p.role, t.name).effect} for t in svc().registry.tools()]

    @app.post("/runs", status_code=201)
    async def create_run(req: RunRequest, p: Principal = Depends(current_user)):
        return await svc().start_run(p, req.task)

    @app.get("/runs")
    def list_runs(p: Principal = Depends(current_user)):
        return svc().store.list_runs(None if p.role == "admin" else p.username)

    @app.get("/runs/{rid}")
    def get_run(rid: str, p: Principal = Depends(current_user)):
        r = svc().store.get_run(rid)
        if not r or (r["username"] != p.username and p.role != "admin"):
            raise HTTPException(404, "run not found")
        return r

    @app.get("/approvals")
    def approvals(p: Principal = Depends(current_user), status_: str = "pending"):
        """Pending approvals this user is allowed to decide (excludes their own requests)."""
        return [a for a in svc().store.list_approvals(status_)
                if svc().policy.can_approve(p.role, a["tool"], a["requested_by"], p.username)[0]]

    @app.post("/approvals/{aid}/decision")
    async def decide(aid: str, d: Decision, p: Principal = Depends(current_user)):
        try:
            return await svc().decide(aid, p, d.approve, d.reason)
        except ApprovalError as e:
            raise HTTPException(e.code, str(e))

    @app.get("/audit")
    def audit(run_id: str | None = None, _: Principal = Depends(require_admin)):
        return svc().store.list_audit(run_id)

    return app


def app_factory() -> FastAPI:   # uvicorn --factory app.api.main:app_factory
    return create_app()
