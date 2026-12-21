"""The command line, run as a real subprocess (no network: simulations and data checks only)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from tests.conftest import ROOT
from tests.test_data_checks import _corrupt


def _cli(*args: str, tmp_path: Path, encoding: str = "cp1252") -> subprocess.CompletedProcess:
    env = {**os.environ, "PYTHONIOENCODING": encoding, "VAR_DIR": str(tmp_path / "var"), "LLM_API_KEY": "",
           "LLM_MODE": "replay"}
    return subprocess.run([sys.executable, "-m", "investigator", *args], cwd=ROOT, env=env, capture_output=True,
                          timeout=120)


def test_report_with_non_cp1252_characters_prints_on_a_cp1252_pipe(tmp_path: Path) -> None:
    """Real failure: a redirected `ask` crashed with UnicodeEncodeError on '−' (Windows pipes default to cp1252)."""
    res = _cli("ask", "Why did net sales fall from August to September?", "--simulate", "write_attempt", tmp_path=tmp_path)
    assert res.returncode == 0, res.stderr.decode("utf-8", "replace")
    out = res.stdout.decode("utf-8")
    assert "SIMULATED" in out and "✓ Every order references an existing customer" in out
    assert (tmp_path / "var" / "investigations").is_dir()  # saved under VAR_DIR, not the repo's var/
    assert str(tmp_path / "var" / "investigations") in out  # and the printed path says so


def test_check_data_passes_on_the_final_db_and_fails_on_bad_data(tmp_path: Path, db_copy: Path) -> None:
    ok = _cli("check-data", tmp_path=tmp_path)
    assert ok.returncode == 0 and b"8 of 8 passed" in ok.stdout
    _corrupt(db_copy)
    bad = _cli("--db", str(db_copy), "check-data", tmp_path=tmp_path)
    assert bad.returncode == 1 and b"1 of 8 passed" in bad.stdout and b"FAIL  Every refund references an existing order" in bad.stdout
