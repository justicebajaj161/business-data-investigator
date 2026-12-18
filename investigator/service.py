"""Glue used by both the CLI and the web app: pick the client, load the parent, run, save, log."""

from __future__ import annotations

from typing import Any

from investigator.agent import run_investigation
from investigator.config import ROOT, Settings, load_settings
from investigator.llm import ChatClient, ChatResult, LLMError, make_client
from investigator.prompts import PROMPT_VERSION
from investigator.simulations import SCENARIOS, scenario_client
from investigator.store import InvestigationStore

REPORTS_DIR = ROOT / "reports"


class _UnavailableClient:
    """Stands in when the configured client cannot be created (e.g. live mode without a key): fails on first use."""

    label = "real"

    def __init__(self, error: LLMError) -> None:
        self.error = error

    def chat(self, request: dict[str, Any]) -> ChatResult:
        raise self.error


def default_store(settings: Settings) -> InvestigationStore:
    return InvestigationStore(settings.var_dir, extra_read_dirs=[REPORTS_DIR])


def choose_client(settings: Settings, simulate: str | None) -> ChatClient:
    if simulate:
        if simulate not in SCENARIOS:
            raise ValueError(f"unknown simulation {simulate!r}; choose from {', '.join(SCENARIOS)}")
        return scenario_client(simulate)
    try:
        return make_client(settings, prompt_version=PROMPT_VERSION)
    except LLMError as exc:
        return _UnavailableClient(exc)


def investigate(
    question: str,
    *,
    settings: Settings | None = None,
    parent_id: str | None = None,
    simulate: str | None = None,
    store: InvestigationStore | None = None,
) -> dict[str, Any]:
    """Run one investigation (optionally a follow-up of `parent_id`), save it and log every query attempt."""
    settings = settings or load_settings()
    store = store or default_store(settings)
    parent = None
    if parent_id:
        parent = store.load(parent_id)
        if parent is None:
            raise LookupError(f"no saved investigation with id {parent_id!r}")
    inv = run_investigation(question, settings=settings, client=choose_client(settings, simulate),
                            parent=parent, simulation=simulate)
    store.save(inv)
    store.log_queries(inv)
    return inv
