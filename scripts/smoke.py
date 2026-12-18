import asyncio, sys, tempfile, json
from app.config import Settings
from app.seed import seed_all, seed_users
from app.agent.service import AgentService
from app.auth.security import Principal

async def main():
    d = tempfile.mkdtemp()
    s = Settings(data_dir=d, llm_backend="mock", jwt_secret="x"); seed_all(s)
    svc = AgentService(s); seed_users(svc.store, "pw")
    await svc.start()
    print("tools:", [t.name for t in svc.registry.tools()])
    r = await svc.start_run(Principal("alice","viewer"), "Check the status of payments and show critical alerts")
    print(r["status"], r["answer"], r["usage"])
    r = await svc.start_run(Principal("alice","viewer"), "restart the payments service")
    print(r["status"], r["answer"])
    r = await svc.start_run(Principal("carol","sre"), "restart the payments service")
    print(r["status"], svc.store.list_approvals("pending"))
    ap = svc.store.list_approvals("pending")[0]
    r = await svc.decide(ap["id"], Principal("dave","admin"), True, "ok")
    print(r["status"], r["answer"], r["calls"])
    await svc.stop()
asyncio.run(main())
