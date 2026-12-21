"""Web API smoke tests (FastAPI TestClient; simulated runs only, so no key and no network)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from investigator.web import create_app
from tests.conftest import FINAL_DB
from tests.helpers import make_settings

Q = "Why did net sales fall from August to September?"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(make_settings(tmp_path, FINAL_DB)))


def test_page_and_config(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "Business Data Investigator" in page.text
    cfg = client.get("/api/config").json()
    assert cfg["llm_mode"] == "replay" and cfg["db_file"] == "data/seed.sqlite"
    assert "write_attempt" in cfg["simulations"] and "api_key_set" in cfg
    assert "sk-" not in str(cfg)


def test_simulated_run_save_load_and_export(client: TestClient) -> None:
    inv = client.post("/api/investigations", json={"question": Q, "simulate": "write_attempt"}).json()
    assert inv["status"] == "complete" and inv["simulation"] == "write_attempt"
    assert client.get(f"/api/investigations/{inv['id']}").json()["id"] == inv["id"]
    listed = client.get("/api/investigations").json()
    assert any(i["id"] == inv["id"] and i["db_file"] == "data/seed.sqlite" for i in listed)  # sidebar shows a non-default DB
    assert inv["data_checks"]["ok"] and inv["data_checks"]["passed"] == 8

    md = client.get(f"/api/investigations/{inv['id']}/export.md")
    assert md.status_code == 200 and "attachment" in md.headers["content-disposition"]
    for section in ("## Answer", "## Metric definitions used", "## Assumptions", "## Executed queries and results",
                    "## Not supported by the data", "## How to reproduce", "SIMULATION"):
        assert section in md.text
    assert "DELETE FROM refunds" in md.text and "rejected" in md.text

    js = client.get(f"/api/investigations/{inv['id']}/export.json").json()
    assert js["queries"][0]["status"] == "rejected"


def test_follow_up_links_to_parent(client: TestClient) -> None:
    parent = client.post("/api/investigations", json={"question": Q, "simulate": "malformed_sql"}).json()
    child = client.post("/api/investigations", json={"question": "Break it down by segment.", "parent_id": parent["id"],
                                                      "simulate": "write_attempt"}).json()
    assert child["parent_id"] == parent["id"]


def test_bad_requests(client: TestClient) -> None:
    assert client.post("/api/investigations", json={"question": ""}).status_code == 422
    assert client.post("/api/investigations", json={"question": Q, "parent_id": "nope"}).status_code == 404
    assert client.post("/api/investigations", json={"question": Q, "simulate": "nope"}).status_code == 400
    assert client.get("/api/investigations/does-not-exist").status_code == 404
    assert client.get("/api/investigations/..%2F..%2Fsecret").status_code == 404


def test_replay_mode_without_recording_fails_visibly(client: TestClient) -> None:
    inv = client.post("/api/investigations", json={"question": "Something never recorded?"}).json()
    assert inv["status"] == "failed" and "replay_miss" in inv["status_reason"]
