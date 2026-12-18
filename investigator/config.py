"""Runtime settings, read only from environment variables (optionally loaded from a local .env file).

No secret is ever logged or written to disk: `Settings.__repr__` hides the API key, and recordings
store only the provider host, model and parameters.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_MODEL = "deepseek-flash"
# DeepSeek-specific: deepseek-flash thinks by default. Non-thinking mode makes temperature effective and avoids
# the rule that reasoning_content must be sent back on every tool turn (see README, "Model configuration").
DEEPSEEK_DEFAULT_EXTRA_BODY: dict = {"thinking": {"type": "disabled"}}

LLMMode = Literal["live", "replay"]


@dataclass(frozen=True)
class Settings:
    llm_mode: LLMMode = "replay"
    llm_base_url: str = DEFAULT_BASE_URL
    llm_api_key: str | None = field(default=None, repr=False)
    llm_model: str = DEFAULT_MODEL
    llm_extra_body: dict = field(default_factory=dict)
    llm_temperature: float = 0.0
    llm_max_tokens: int = 2000
    llm_timeout_s: float = 90.0
    db_path: Path = ROOT / "data" / "seed.sqlite"
    replay_dir: Path = ROOT / "replays"
    var_dir: Path = ROOT / "var"
    max_query_attempts: int = 6
    max_model_turns: int = 10
    max_repair_turns: int = 2
    sql_timeout_s: float = 2.0
    max_result_rows: int = 200

    @property
    def provider_host(self) -> str:
        return urlparse(self.llm_base_url).netloc or self.llm_base_url

    def public_summary(self) -> dict:
        """Settings that are safe to show in the UI and to save in reports (no key, no full URL path)."""
        return {
            "llm_mode": self.llm_mode,
            "provider_host": self.provider_host,
            "model": self.llm_model,
            "temperature": self.llm_temperature,
            "max_tokens": self.llm_max_tokens,
            "extra_body": self.llm_extra_body,
            "api_key_set": bool(self.llm_api_key),
            "db_file": self.db_path.name,
            "max_query_attempts": self.max_query_attempts,
            "sql_timeout_s": self.sql_timeout_s,
            "max_result_rows": self.max_result_rows,
        }


def _resolve_path(value: str | None, default: Path) -> Path:
    if not value:
        return default
    p = Path(value)
    return p if p.is_absolute() else (ROOT / p)


def _extra_body(raw: str | None, base_url: str) -> dict:
    if raw is not None and raw.strip():
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("LLM_EXTRA_BODY must be a JSON object")
        return parsed
    if raw is not None:  # explicitly set to empty -> send nothing extra
        return {}
    return dict(DEEPSEEK_DEFAULT_EXTRA_BODY) if "api.deepseek.com" in base_url else {}


def load_settings(env: dict[str, str] | None = None, *, use_dotenv: bool = True) -> Settings:
    """Build Settings from `env` (defaults to os.environ, after loading ROOT/.env if present)."""
    if env is None:
        if use_dotenv:
            load_dotenv(ROOT / ".env", override=False)
        env = dict(os.environ)

    mode = env.get("LLM_MODE", "replay").strip().lower()
    if mode not in ("live", "replay"):
        raise ValueError(f"LLM_MODE must be 'live' or 'replay', got {mode!r}")
    base_url = env.get("LLM_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/") or DEFAULT_BASE_URL

    return Settings(
        llm_mode=mode,  # type: ignore[arg-type]
        llm_base_url=base_url,
        llm_api_key=(env.get("LLM_API_KEY") or "").strip() or None,
        llm_model=env.get("LLM_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        llm_extra_body=_extra_body(env.get("LLM_EXTRA_BODY"), base_url),
        llm_temperature=float(env.get("LLM_TEMPERATURE", "0")),
        llm_max_tokens=int(env.get("LLM_MAX_TOKENS", "2000")),
        db_path=_resolve_path(env.get("DB_PATH"), Settings.db_path),
        replay_dir=_resolve_path(env.get("LLM_REPLAY_DIR"), Settings.replay_dir),
        var_dir=_resolve_path(env.get("VAR_DIR"), Settings.var_dir),
    )
