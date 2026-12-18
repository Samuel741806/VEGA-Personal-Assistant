"""Runtime configuration for VEGA.

Everything is environment-driven and optional. With no keys at all the
backend runs in demo mode: local brain, local SQLite memory, browser voice.
"""

from __future__ import annotations

import os
from pathlib import Path

from typing import Final

BACKEND_DIR = Path(__file__).resolve().parent.parent
ON_VERCEL: Final[bool] = bool(os.getenv("VERCEL"))
DEFAULT_DB_PATH = (
    Path("/tmp/vega.sqlite")
    if ON_VERCEL
    else BACKEND_DIR / "data" / "vega.sqlite"
)
LEGACY_DB_PATH = BACKEND_DIR / "data" / "jarvis.sqlite"


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency)."""
    env_file = BACKEND_DIR / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _truthy(name: str, default: bool = False) -> bool:
    raw = env(name)
    if not raw:
        return default
    return raw.lower() not in {"0", "false", "no", "off"}


class Settings:
    @property
    def gemini_api_key(self) -> str:
        return env("GEMINI_API_KEY") or env("GOOGLE_API_KEY")

    @property
    def db_path(self) -> Path:
        raw = env("VEGA_DB_PATH") or env("JARVIS_DB_PATH")
        if not raw:
            return DEFAULT_DB_PATH
        path = Path(raw).expanduser()
        return path if path.is_absolute() else (BACKEND_DIR / path).resolve()

    @property
    def openai_api_key(self) -> str:
        return env("OPENAI_API_KEY")

    @property
    def llm_api_key(self) -> str:
        return self.openai_api_key or self.gemini_api_key

    @property
    def llm_provider(self) -> str:
        if self.gemini_api_key and not self.openai_api_key:
            return "gemini"
        if self.openai_api_key:
            return "openai"
        return "demo"

    @property
    def openai_base_url(self) -> str:
        if self.gemini_api_key and not self.openai_api_key:
            return env(
                "GEMINI_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta/openai",
            ).rstrip("/")
        return env("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")

    @property
    def openai_model(self) -> str:
        if self.gemini_api_key and not self.openai_api_key:
            return env("GEMINI_MODEL", "gemini-3.5-flash-lite")
        return env("OPENAI_MODEL", "gpt-4o-mini")

    @property
    def vision_model(self) -> str:
        return env("VEGA_VISION_MODEL") or env("OPENAI_VISION_MODEL") or self.openai_model

    @property
    def transcribe_model(self) -> str:
        return env("OPENAI_TRANSCRIBE_MODEL", "whisper-1")

    @property
    def tavily_api_key(self) -> str:
        return env("TAVILY_API_KEY")

    @property
    def serper_api_key(self) -> str:
        return env("SERPER_API_KEY")

    @property
    def cors_origins(self) -> list[str]:
        raw = env("VEGA_CORS_ORIGINS") or env(
            "JARVIS_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
        )
        return [origin.strip() for origin in raw.split(",") if origin.strip()]

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def search_provider(self) -> str:
        if self.tavily_api_key:
            return "tavily"
        if self.serper_api_key:
            return "serper"
        return "bing"

    @property
    def computer_control_enabled(self) -> bool:
        if ON_VERCEL:
            return False
        return _truthy("VEGA_COMPUTER_CONTROL", True)

    @property
    def computer_control_allow_remote(self) -> bool:
        return _truthy("VEGA_ALLOW_REMOTE_CONTROL", False)


settings = Settings()
