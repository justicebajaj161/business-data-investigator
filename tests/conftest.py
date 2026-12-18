"""Shared fixtures. Expected values are loaded from the hand-verified reference files, never from app output."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SUPPLIED_SEED_DB = ROOT / "tasks" / "data" / "seed.sqlite"
FINAL_DB = ROOT / "data" / "seed.sqlite"
SEED_EXPECTED_PATH = ROOT / "tasks" / "data" / "expected-seed-results.json"
EXTENDED_EXPECTED_PATH = ROOT / "tests" / "reference" / "expected_extended.json"


@pytest.fixture(scope="session")
def expected_seed() -> dict:
    return json.loads(SEED_EXPECTED_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def expected_extended() -> dict:
    return json.loads(EXTENDED_EXPECTED_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def db_copy(tmp_path: Path) -> Path:
    """A throwaway copy of the final DB, for tests that attempt writes (the real file is never put at risk)."""
    target = tmp_path / "copy.sqlite"
    shutil.copyfile(FINAL_DB, target)
    return target
