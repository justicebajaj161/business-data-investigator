"""The five demonstration checks (investigator/checks.py) as tests.

Checks 1, 2, 3 and 5 use the saved REAL investigations in reports/ and the recorded responses in replays/.
If nothing has been recorded yet they are skipped here with the reason shown (scripts/run_checks.py reports them
as FAIL instead, so the gap is never hidden). Check 4 needs no recordings.
"""

from __future__ import annotations

import pytest

from investigator import checks
from investigator.checks import MissingRecording, recordings_index


def _require_recordings() -> None:
    try:
        recordings_index()
    except MissingRecording as exc:
        pytest.skip(str(exc))


def _assert(result: checks.CheckResult) -> None:
    failed = [f"{r.assertion}: expected {r.expected!r}, observed {r.observed!r}" for r in result.rows if not r.passed]
    assert result.error is None, result.error
    assert result.rows, "check produced no assertions"
    assert not failed, "\n".join(failed)


@pytest.mark.parametrize("fn", [checks.check_1_main_totals, checks.check_2_multi_refund_order,
                                checks.check_3_follow_up_segments, checks.check_5_saved_report_reproduces],
                         ids=["check1", "check2", "check3", "check5"])
def test_checks_using_real_recordings(fn) -> None:
    _require_recordings()
    _assert(fn())


def test_check4_write_rejected_db_unchanged_and_counted() -> None:
    _assert(checks.check_4_write_rejected())


def test_check4_fails_loudly_if_a_write_got_through(monkeypatch: pytest.MonkeyPatch) -> None:
    """Meta-test: the check really compares checksums (a fake checksum change must make it fail)."""
    calls = iter(["before", "after-different"])
    monkeypatch.setattr(checks, "database_checksum", lambda _p: next(calls))
    result = checks.check_4_write_rejected()
    assert not result.passed
    assert any(r.assertion.startswith("DB sha256") and not r.passed for r in result.rows)
