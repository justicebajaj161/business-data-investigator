"""Chat-completion clients behind one interface.

  LiveClient     real calls to an OpenAI-compatible /chat/completions endpoint (DeepSeek by default).
                 Every successful request/response pair is saved to replays/<request_hash>.json, labeled "real".
  ReplayClient   no network and no API key: returns the saved real response whose request hash matches exactly.
                 Labeled "replayed". A request that was never recorded fails clearly (no guessing, no fallback).
  ScriptedClient returns pre-written assistant messages for simulated failure scenarios. Labeled "simulated".

The request hash covers the complete request body (model, messages, tools, parameters). Tool results sent back
to the model are deterministic, so replaying a recorded investigation reproduces the same conversation turn by turn.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Literal, Protocol

import httpx

from investigator.config import Settings

Label = Literal["real", "replayed", "simulated"]


class LLMError(Exception):
    """A model/API failure, with a category the UI can show: config | auth | rate_limit | timeout | api_error |
    bad_response | replay_miss | simulated."""

    def __init__(self, category: str, message: str) -> None:
        super().__init__(message)
        self.category = category
        self.message = message


@dataclass
class ChatResult:
    message: dict[str, Any]  # the assistant message (content, tool_calls, optional reasoning_content)
    label: Label
    request_hash: str
    finish_reason: str | None = None
    usage: dict[str, Any] = field(default_factory=dict)
    latency_ms: int | None = None
    recording: str | None = None  # replay file name (real / replayed)
    recorded_at: str | None = None


class ChatClient(Protocol):
    label: Label

    def chat(self, request: dict[str, Any]) -> ChatResult: ...


def build_request(settings: Settings, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": list(messages),  # snapshot: the agent keeps appending to its own list after this call
        "tools": tools,
        "temperature": settings.llm_temperature,
        "max_tokens": settings.llm_max_tokens,
    }
    body.update(settings.llm_extra_body)  # e.g. {"thinking": {"type": "disabled"}} for DeepSeek
    return body


def request_hash(request: dict[str, Any]) -> str:
    canonical = json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _parse_response(raw: dict[str, Any]) -> tuple[dict[str, Any], str | None, dict[str, Any]]:
    """Extract (assistant message, finish_reason, usage) or raise LLMError('bad_response')."""
    try:
        choice = raw["choices"][0]
        msg = choice["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError("bad_response", f"response has no choices[0].message: {str(raw)[:200]}") from exc
    if not isinstance(msg, dict):
        raise LLMError("bad_response", "choices[0].message is not an object")
    message: dict[str, Any] = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        message["tool_calls"] = [
            {"id": tc["id"], "type": "function", "function": {"name": tc["function"]["name"], "arguments": tc["function"]["arguments"]}}
            for tc in msg["tool_calls"]
        ]
    if msg.get("reasoning_content"):  # thinking mode: must be sent back on later turns (DeepSeek docs)
        message["reasoning_content"] = msg["reasoning_content"]
    return message, choice.get("finish_reason"), raw.get("usage") or {}


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


class LiveClient:
    label: Label = "real"

    def __init__(self, settings: Settings, *, prompt_version: str, transport: httpx.BaseTransport | None = None) -> None:
        if not settings.llm_api_key:
            raise LLMError("config", "LLM_API_KEY is not set. Add it to .env, or use LLM_MODE=replay to replay recordings.")
        self.settings = settings
        self.prompt_version = prompt_version
        self.replay_dir = settings.replay_dir
        self._http = httpx.Client(
            base_url=settings.llm_base_url,
            headers={"Authorization": f"Bearer {settings.llm_api_key}", "Content-Type": "application/json"},
            timeout=settings.llm_timeout_s,
            transport=transport,
        )

    def chat(self, request: dict[str, Any]) -> ChatResult:
        h = request_hash(request)
        started = time.monotonic()
        raw = self._post_with_retry(request)
        latency = int((time.monotonic() - started) * 1000)
        message, finish, usage = _parse_response(raw)
        recorded_at = _utc_now()
        name = self._record(h, request, raw, latency, recorded_at)
        return ChatResult(message, "real", h, finish, usage, latency, recording=name, recorded_at=recorded_at)

    def _post_with_retry(self, request: dict[str, Any]) -> dict[str, Any]:
        last: LLMError | None = None
        for attempt in range(2):  # one retry, only for rate limits / server errors / timeouts
            try:
                resp = self._http.post("/chat/completions", json=request)
            except httpx.TimeoutException:
                last = LLMError("timeout", f"no response from {self.settings.provider_host} within {self.settings.llm_timeout_s:g}s")
            except httpx.HTTPError as exc:
                last = LLMError("api_error", f"connection to {self.settings.provider_host} failed: {type(exc).__name__}")
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise LLMError("bad_response", "provider returned non-JSON content") from exc
                detail = resp.text[:300]
                if resp.status_code in (401, 403):
                    raise LLMError("auth", f"HTTP {resp.status_code}: the API key was rejected ({detail})")
                if resp.status_code == 429:
                    last = LLMError("rate_limit", f"HTTP 429: rate limited ({detail})")
                elif resp.status_code >= 500:
                    last = LLMError("api_error", f"HTTP {resp.status_code} from provider ({detail})")
                else:
                    raise LLMError("api_error", f"HTTP {resp.status_code}: {detail}")
            if attempt == 0:
                time.sleep(2)
        assert last is not None
        raise last

    def _record(self, h: str, request: dict[str, Any], raw: dict[str, Any], latency: int, recorded_at: str) -> str:
        """Save a real call. An existing recording is never overwritten: replay keeps serving the first real response
        for a request (the one saved reports were built from), and a later identical call is kept next to it as
        <hash>.<timestamp>.json."""
        self.replay_dir.mkdir(parents=True, exist_ok=True)
        name = f"{h}.json"
        if (self.replay_dir / name).exists():
            stamp = "".join(ch for ch in recorded_at if ch.isdigit())[:14]
            n = 0
            while (self.replay_dir / (name := f"{h}.{stamp}{f'-{n}' if n else ''}.json")).exists():
                n += 1
        record = {
            "label": "real",
            "recorded_at": recorded_at,
            "provider_host": self.settings.provider_host,
            "model": request.get("model"),
            "response_model": raw.get("model"),
            "system_fingerprint": raw.get("system_fingerprint"),
            "prompt_version": self.prompt_version,
            "request_hash": h,
            "latency_ms": latency,
            "request": request,  # contains no credentials (the key is only in the HTTP header)
            "response": raw,
        }
        (self.replay_dir / name).write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
        return name


class ReplayClient:
    label: Label = "replayed"

    def __init__(self, replay_dir: Path) -> None:
        self.replay_dir = Path(replay_dir)

    def chat(self, request: dict[str, Any]) -> ChatResult:
        h = request_hash(request)
        path = self.replay_dir / f"{h}.json"
        if not path.is_file():
            raise LLMError(
                "replay_miss",
                f"No recorded real response matches this request (hash {h[:12]}...). Replay mode only reproduces "
                "investigations that were recorded live with the same question, data, prompt version and model "
                "settings. Use LLM_MODE=live with an API key to investigate a new question.",
            )
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("label") != "real":
            raise LLMError("bad_response", f"{path.name} is not labeled as a real recording")
        message, finish, usage = _parse_response(record["response"])
        return ChatResult(
            message, "replayed", h, finish, usage, record.get("latency_ms"),
            recording=path.name, recorded_at=record.get("recorded_at"),
        )


ScriptStep = dict[str, Any] | LLMError | Callable[[dict[str, Any]], dict[str, Any]]


class ScriptedClient:
    """Plays a fixed script of assistant messages (or raises scripted LLMErrors). Used for simulations and tests."""

    label: Label = "simulated"

    def __init__(self, steps: list[ScriptStep]) -> None:
        self.steps = list(steps)
        self.requests: list[dict[str, Any]] = []

    def chat(self, request: dict[str, Any]) -> ChatResult:
        self.requests.append(request)
        if not self.steps:
            raise LLMError("simulated", "Simulated script ended (no more scripted responses).")
        step = self.steps.pop(0)
        if isinstance(step, LLMError):
            raise step
        message = dict(step(request) if callable(step) else step)
        finish = message.pop("_finish", "stop")  # a step may simulate e.g. finish_reason="length" (cut-off output)
        return ChatResult({"role": "assistant", **message}, "simulated", request_hash(request), finish)


def make_client(settings: Settings, *, prompt_version: str) -> ChatClient:
    if settings.llm_mode == "live":
        return LiveClient(settings, prompt_version=prompt_version)
    return ReplayClient(settings.replay_dir)
