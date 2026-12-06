"""Configuration loader with built-in .env file support."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(env_path: str | Path = ".env", *, override: bool = False) -> dict[str, str]:
    """Parse a .env file into os.environ without external dependencies."""
    path = Path(env_path)
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if not key:
            continue
        loaded[key] = value
        if override or key not in os.environ:
            os.environ[key] = value

    return loaded


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class AppConfig:
    """Runtime configuration resolved from environment variables."""

    client_secret_file: str
    token_file: str
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    watch_dir: str
    default_privacy: str
    default_category: str
    upload_backend: str = "browser"
    browser_profile_dir: str = "./browser_profile"
    browser_channel: str = "chrome"
    browser_headless: bool = False

    @classmethod
    def from_env(cls, env_path: str | Path = ".env") -> AppConfig:
        """Load .env (if present) and construct an AppConfig instance."""
        load_dotenv(env_path)
        return cls(
            client_secret_file=os.environ.get("YOUTUBE_CLIENT_SECRET", "client_secret.json"),
            token_file=os.environ.get("YOUTUBE_TOKEN_FILE", "token.json"),
            llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
            llm_base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").strip(),
            llm_model=os.environ.get("LLM_MODEL", "gpt-4o-mini").strip(),
            watch_dir=os.environ.get("WATCH_DIR", "./videos").strip(),
            default_privacy=os.environ.get("DEFAULT_PRIVACY", "private").strip(),
            default_category=os.environ.get("DEFAULT_CATEGORY", "22").strip(),
            upload_backend=os.environ.get("UPLOAD_BACKEND", "browser").strip() or "browser",
            browser_profile_dir=os.environ.get("BROWSER_PROFILE_DIR", "./browser_profile").strip()
            or "./browser_profile",
            browser_channel=os.environ.get("BROWSER_CHANNEL", "chrome").strip(),
            browser_headless=_parse_bool(os.environ.get("BROWSER_HEADLESS"), default=False),
        )
