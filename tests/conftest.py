import asyncio
import pytest
import pytest_asyncio

from app.agent.llm import MockLLM
from app.agent.service import AgentService
from app.config import Settings
from app.seed import seed_all, seed_users

PW = "test-password-123"


@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=tmp_path, llm_backend="mock", jwt_secret="unit-test-secret-unit-test-secret-1234", tool_timeout_s=10)
    seed_all(s)
    return s


@pytest_asyncio.fixture
async def svc(settings):
    s = AgentService(settings, llm=MockLLM())
    seed_users(s.store, PW)
    await s.start()
    yield s
    await s.stop()
