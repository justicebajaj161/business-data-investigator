"""Live client (through a mock HTTP transport), recording, replay and error mapping. No network is used."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from investigator.agent import run_investigation
from investigator.llm import LiveClient, LLMError, ReplayClient, build_request
from investigator.simulations import SEGMENT_REFUNDS_SQL, TOTALS_SQL, _valid_report
from tests.conftest import FINAL_DB
from tests.helpers import completion, make_settings, tool_call

Q = "Why did net sales fall from August to September?"
FAKE_KEY = "sk-test-not-a-real-key"


def _scripted_transport(seen: list[httpx.Request]) -> httpx.MockTransport:
    responses = [
        completion({"content": None, "tool_calls": [tool_call(1, "run_sql", {"sql": TOTALS_SQL, "purpose": "totals"})]}),
        completion({"content": None, "tool_calls": [tool_call(2, "run_sql", {"sql": SEGMENT_REFUNDS_SQL, "purpose": "segments"})]}),
        completion({"content": None, "tool_calls": [tool_call(3, "submit_report", _valid_report("Q1", "Q2"))]}),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=responses[len(seen) - 1])

    return httpx.MockTransport(handler)


def test_record_then_replay_reproduces_the_investigation(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, FINAL_DB, llm_mode="live", llm_api_key=FAKE_KEY)
    seen: list[httpx.Request] = []
    live = LiveClient(settings, prompt_version="v1", transport=_scripted_transport(seen))
    recorded = run_investigation(Q, settings=settings, client=live)

    assert recorded["status"] == "complete" and recorded["meta"]["labels"] == ["real"]
    assert seen[0].headers["authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(seen[0].content)
    assert body["model"] == "deepseek-flash" and body["thinking"] == {"type": "disabled"} and body["temperature"] == 0.0

    files = sorted(settings.replay_dir.glob("*.json"))
    assert len(files) == 3
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert FAKE_KEY not in text  # no secret ever reaches disk
        rec = json.loads(text)
        assert rec["label"] == "real" and rec["model"] == "deepseek-flash" and rec["prompt_version"] == "v1"
        assert rec["recorded_at"] and rec["request_hash"] == f.stem

    replayed = run_investigation(Q, settings=settings, client=ReplayClient(settings.replay_dir))
    assert replayed["meta"]["labels"] == ["replayed"]
    strip = lambda qs: [(q["query_id"], q["sql"], q["status"], q["result"]["columns"], q["result"]["rows"]) for q in qs]  # noqa: E731
    assert strip(replayed["queries"]) == strip(recorded["queries"])
    assert replayed["report"] == recorded["report"]
    assert replayed["verification"] == recorded["verification"]


def test_a_live_rerun_never_overwrites_an_existing_recording(tmp_path: Path) -> None:
    """Asking a recorded question again in live mode must not replace the recording a saved report depends on."""
    settings = make_settings(tmp_path, FINAL_DB, llm_mode="live", llm_api_key=FAKE_KEY)
    run_investigation(Q, settings=settings, client=LiveClient(settings, prompt_version="v1", transport=_scripted_transport([])))
    originals = {f.name: f.read_bytes() for f in settings.replay_dir.glob("*.json")}
    run_investigation(Q, settings=settings, client=LiveClient(settings, prompt_version="v1", transport=_scripted_transport([])))

    files = sorted(f.name for f in settings.replay_dir.glob("*.json"))
    assert len(files) == 6  # 3 originals + 3 kept next to them
    assert all((settings.replay_dir / n).read_bytes() == b for n, b in originals.items())  # untouched
    extra = [n for n in files if n not in originals]
    assert all(n.split(".")[0] + ".json" in originals and n.count(".") == 2 for n in extra)
    assert run_investigation(Q, settings=settings, client=ReplayClient(settings.replay_dir))["status"] == "complete"


def test_replay_miss_is_a_clear_failure(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, FINAL_DB)
    inv = run_investigation("A question nobody recorded", settings=settings, client=ReplayClient(settings.replay_dir))
    assert inv["status"] == "failed" and "replay_miss" in inv["status_reason"]
    assert "LLM_MODE=live" in inv["status_reason"]


def test_live_client_requires_a_key(tmp_path: Path) -> None:
    with pytest.raises(LLMError) as exc:
        LiveClient(make_settings(tmp_path, FINAL_DB, llm_mode="live", llm_api_key=None), prompt_version="v1")
    assert exc.value.category == "config"


@pytest.mark.parametrize(
    ("status", "body", "category"),
    [(401, "bad key", "auth"), (400, "bad request", "api_error"), (500, "boom", "api_error"), (429, "slow down", "rate_limit")],
)
def test_http_errors_map_to_categories(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: int, body: str, category: str) -> None:
    monkeypatch.setattr("investigator.llm.time.sleep", lambda s: None)
    settings = make_settings(tmp_path, FINAL_DB, llm_mode="live", llm_api_key=FAKE_KEY)
    client = LiveClient(settings, prompt_version="v1", transport=httpx.MockTransport(lambda r: httpx.Response(status, text=body)))
    with pytest.raises(LLMError) as exc:
        client.chat(build_request(settings, [{"role": "user", "content": "hi"}], []))
    assert exc.value.category == category
    assert not list(settings.replay_dir.glob("*.json"))  # failures are not recorded as real responses


def test_malformed_provider_response_is_bad_response(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, FINAL_DB, llm_mode="live", llm_api_key=FAKE_KEY)
    client = LiveClient(settings, prompt_version="v1", transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"choices": []})))
    with pytest.raises(LLMError) as exc:
        client.chat(build_request(settings, [{"role": "user", "content": "hi"}], []))
    assert exc.value.category == "bad_response"
