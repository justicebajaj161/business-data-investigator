"""Test helpers: settings pointing at temp dirs, and OpenAI-format fake responses."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any

from investigator.config import Settings


def make_settings(tmp_path: Path, db_path: Path, **overrides: Any) -> Settings:
    base = Settings(
        llm_mode="replay",
        llm_api_key=None,
        llm_extra_body={"thinking": {"type": "disabled"}},
        db_path=db_path,
        replay_dir=tmp_path / "replays",
        var_dir=tmp_path / "var",
    )
    return dataclasses.replace(base, **overrides)


def completion(message: dict[str, Any], *, finish: str = "tool_calls") -> dict[str, Any]:
    """An OpenAI-compatible chat completion body wrapping one assistant message."""
    return {
        "id": "cmpl-test",
        "object": "chat.completion",
        "model": "deepseek-flash",
        "system_fingerprint": "fp_test",
        "choices": [{"index": 0, "message": {"role": "assistant", **message}, "finish_reason": finish}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
    }


def tool_call(n: int, name: str, args: dict[str, Any]) -> dict[str, Any]:
    return {"id": f"call_{n}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
