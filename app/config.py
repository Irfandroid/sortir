from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(path: Path) -> None:
    """Load a small .env file without adding a dependency."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


@dataclass(frozen=True)
class Settings:
    db_path: Path
    llm_provider: str
    gemini_api_key: str | None
    gemini_model: str
    ollama_base_url: str
    ollama_model: str
    seed_demo: bool
    request_timeout: float

    @classmethod
    def from_env(cls, env_file: Path | None = None) -> "Settings":
        load_env_file(env_file or BASE_DIR / ".env")
        db_value = os.environ.get("SORTIR_DB", "data/sortir.db")
        db_path = Path(db_value)
        if not db_path.is_absolute():
            db_path = BASE_DIR / db_path
        return cls(
            db_path=db_path,
            llm_provider=os.environ.get("LLM_PROVIDER", "gemini").strip().lower(),
            gemini_api_key=os.environ.get("GEMINI_API_KEY") or None,
            gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/"),
            ollama_model=os.environ.get("OLLAMA_MODEL", "qwen2.5:0.5b"),
            seed_demo=os.environ.get("SORTIR_SEED_DEMO", "1") not in {"0", "false", "False"},
            request_timeout=float(os.environ.get("SORTIR_REQUEST_TIMEOUT", "60")),
        )

    @property
    def provider_ready(self) -> bool:
        if self.llm_provider == "gemini":
            return bool(self.gemini_api_key)
        if self.llm_provider == "ollama":
            return bool(self.ollama_base_url)
        if self.llm_provider == "mock":
            return True
        return False
