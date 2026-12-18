"""Settings come only from environment variables; blank values mean defaults; the key is never exposed."""

from __future__ import annotations

from investigator.config import DEFAULT_MODEL, load_settings


def test_blank_values_fall_back_to_defaults() -> None:
    s = load_settings({"LLM_MODE": "", "LLM_BASE_URL": "", "LLM_MODEL": "", "LLM_EXTRA_BODY": "", "LLM_TEMPERATURE": ""})
    assert s.llm_mode == "replay" and s.llm_model == DEFAULT_MODEL and s.llm_temperature == 0.0
    assert s.llm_extra_body == {"thinking": {"type": "disabled"}}  # DeepSeek default: non-thinking mode


def test_extra_body_can_be_disabled_or_overridden_and_is_provider_aware() -> None:
    assert load_settings({"LLM_EXTRA_BODY": "{}"}).llm_extra_body == {}
    assert load_settings({"LLM_BASE_URL": "https://example.invalid/v1"}).llm_extra_body == {}
    assert load_settings({"LLM_EXTRA_BODY": '{"top_p": 1}'}).llm_extra_body == {"top_p": 1}


def test_api_key_is_never_in_repr_or_public_summary() -> None:
    s = load_settings({"LLM_API_KEY": "sk-secret-value", "LLM_MODE": "live"})
    assert "sk-secret-value" not in repr(s)
    assert "sk-secret-value" not in str(s.public_summary()) and s.public_summary()["api_key_set"] is True
