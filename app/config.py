"""Central configuration, read from environment variables."""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

log = logging.getLogger("platform")

ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(_env("DATA_DIR", str(ROOT / "var"))))
    workspace_root: Path | None = None   # repo the code MCP server may touch
    jwt_secret: str = field(default_factory=lambda: _env("JWT_SECRET", ""))
    jwt_ttl_minutes: int = int(_env("JWT_TTL_MINUTES", "60"))
    llm_backend: str = _env("LLM_BACKEND", "ollama")        # ollama | mock
    ollama_model: str = _env("OLLAMA_MODEL", "llama3.2")
    ollama_url: str = _env("OLLAMA_URL", "http://localhost:11434")
    max_steps: int = int(_env("MAX_STEPS", "8"))
    tool_timeout_s: float = float(_env("TOOL_TIMEOUT_S", "20"))
    tool_retries: int = int(_env("TOOL_RETRIES", "2"))
    policy_path: Path = field(default_factory=lambda: Path(_env("POLICY_PATH", str(ROOT / "app/auth/policy.json"))))

    def __post_init__(self) -> None:
        self.data_dir = Path(self.data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if self.workspace_root is None:
            self.workspace_root = Path(_env("WORKSPACE_ROOT", str(self.data_dir / "workspace")))
        self.workspace_root = Path(self.workspace_root)
        if not self.jwt_secret:
            self.jwt_secret = secrets.token_urlsafe(48)
            log.warning("JWT_SECRET not set: generated an ephemeral one. Tokens die on restart. "
                        "Set JWT_SECRET in any real deployment.")

    @property
    def app_db(self) -> Path:
        return self.data_dir / "platform.db"

    @property
    def checkpoint_db(self) -> Path:
        return self.data_dir / "checkpoints.db"

    @property
    def demo_db(self) -> Path:
        return self.data_dir / "demo.db"

    @property
    def monitor_state(self) -> Path:
        return self.data_dir / "monitoring.json"
