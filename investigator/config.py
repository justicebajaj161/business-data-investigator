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
    llm_max_tokens: int = 8000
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
    def db_label(self) -> str:
        """DB path relative to the repo (data/seed.sqlite vs tasks/data/seed.sqlite share a file name)."""
        try:
            return self.db_path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            return self.db_path.name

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
            "db_file": self.db_label,
            "replay_dir": _label(self.replay_dir),
            "max_query_attempts": self.max_query_attempts,
            "sql_timeout_s": self.sql_timeout_s,
            "max_result_rows": self.max_result_rows,
        }


def _label(path: Path) -> str:
    """Repo-relative POSIX path when inside the repository (never an absolute user path in the UI or reports)."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def _resolve_path(value: str | None, default: Path) -> Path:
    if not value:
        return default
    p = Path(value)
    return p if p.is_absolute() else (ROOT / p)


def _extra_body(raw: str | None, base_url: str) -> dict:
    """Unset/blank -> provider default (DeepSeek: thinking disabled). '{}' -> send nothing extra."""
    if raw is None:
        return dict(DEEPSEEK_DEFAULT_EXTRA_BODY) if "api.deepseek.com" in base_url else {}
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("LLM_EXTRA_BODY must be a JSON object")
    return parsed


def load_settings(env: dict[str, str] | None = None, *, use_dotenv: bool = True) -> Settings:
    """Build Settings from `env` (defaults to os.environ, after loading ROOT/.env if present).

    Blank values count as unset, so a copied .env.example works as-is.
    """
    if env is None:
        if use_dotenv:
            load_dotenv(ROOT / ".env", override=False)
        env = dict(os.environ)

    def get(key: str) -> str | None:
        value = (env.get(key) or "").strip()
        return value or None

    mode = (get("LLM_MODE") or "replay").lower()
    if mode not in ("live", "replay"):
        raise ValueError(f"LLM_MODE must be 'live' or 'replay', got {mode!r}")
    base_url = (get("LLM_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")

    return Settings(
        llm_mode=mode,  # type: ignore[arg-type]
        llm_base_url=base_url,
        llm_api_key=get("LLM_API_KEY"),
        llm_model=get("LLM_MODEL") or DEFAULT_MODEL,
        llm_extra_body=_extra_body(get("LLM_EXTRA_BODY"), base_url),
        llm_temperature=float(get("LLM_TEMPERATURE") or "0"),
        llm_max_tokens=int(get("LLM_MAX_TOKENS") or "8000"),
        db_path=_resolve_path(get("DB_PATH"), Settings.db_path),
        replay_dir=_resolve_path(get("LLM_REPLAY_DIR"), Settings.replay_dir),
        var_dir=_resolve_path(get("VAR_DIR"), Settings.var_dir),
    )
