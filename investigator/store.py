"""Persistence: one JSON file per investigation, plus an append-only JSONL log of every query attempt.

Runtime output goes under var/ (gitignored). Saved real investigations are kept under reports/ and are
also listed (read-only), so a reviewer sees them in the UI right after cloning.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from investigator.report import render_markdown

_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,120}$")


class InvestigationStore:
    def __init__(self, var_dir: Path, extra_read_dirs: list[Path] | None = None) -> None:
        self.dir = Path(var_dir) / "investigations"
        self.query_log = Path(var_dir) / "query_log.jsonl"
        self.read_dirs = [self.dir] + [Path(d) for d in (extra_read_dirs or [])]

    def save(self, inv: dict[str, Any]) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / f"{inv['id']}.json"
        path.write_text(json.dumps(inv, ensure_ascii=False, indent=1), encoding="utf-8")
        (self.dir / f"{inv['id']}.md").write_text(render_markdown(inv), encoding="utf-8")
        return path

    def log_queries(self, inv: dict[str, Any]) -> None:
        """Append every query attempt (model and app), linked to the investigation and its question."""
        self.query_log.parent.mkdir(parents=True, exist_ok=True)
        with self.query_log.open("a", encoding="utf-8") as fh:
            for q in inv["queries"]:
                fh.write(json.dumps({
                    "logged_at": q["executed_at"],
                    "investigation_id": inv["id"],
                    "parent_id": inv.get("parent_id"),
                    "question": inv["question"],
                    "query_id": q["query_id"],
                    "source": q["source"],
                    "attempt": q["attempt"],
                    "status": q["status"],
                    "triggered_by": q["triggered_by_label"],
                    "purpose": q["purpose"],
                    "sql": q["sql"],
                    "row_count": q["result"].get("row_count"),
                    "error_type": q["result"].get("error_type"),
                    "error": q["result"].get("error"),
                }, ensure_ascii=False) + "\n")

    def load(self, inv_id: str) -> dict[str, Any] | None:
        if not _ID_RE.match(inv_id):
            return None
        for d in self.read_dirs:
            path = d / f"{inv_id}.json"
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        return None

    def list(self) -> list[dict[str, Any]]:
        items: dict[str, dict[str, Any]] = {}
        for d in self.read_dirs:
            if not d.is_dir():
                continue
            for path in d.glob("*.json"):
                try:
                    inv = json.loads(path.read_text(encoding="utf-8"))
                    items.setdefault(inv["id"], {
                        "id": inv["id"],
                        "question": inv["question"],
                        "status": inv["status"],
                        "created_at": inv["created_at"],
                        "parent_id": inv.get("parent_id"),
                        "labels": inv["meta"]["labels"],
                        "simulation": inv.get("simulation"),
                        "saved_in": "reports" if d != self.dir else "local",
                        "db_file": inv["meta"].get("db_file"),
                    })
                except (OSError, ValueError, KeyError):
                    continue
        return sorted(items.values(), key=lambda i: i["created_at"], reverse=True)
