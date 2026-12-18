"""FastAPI app: one investigation page plus a small JSON API.

  GET  /                                  the page (static/index.html)
  GET  /api/config                        mode, model, DB, limits, simulations, recorded (replayable) questions
  GET  /api/investigations                saved investigations (local runs + committed reports/)
  POST /api/investigations                {question, parent_id?, simulate?} -> run and return the investigation
  GET  /api/investigations/{id}           one investigation
  GET  /api/investigations/{id}/export.md | export.json   reproducible export
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from investigator import __version__
from investigator.config import Settings, load_settings
from investigator.prompts import PROMPT_VERSION
from investigator.report import render_markdown
from investigator.service import REPORTS_DIR, default_store, investigate
from investigator.simulations import SCENARIOS

STATIC_DIR = Path(__file__).parent / "static"
EXAMPLE_QUESTIONS = [
    "Why did net sales fall from August to September?",
    "How did refunds change from July to August?",
    "Which orders were refunded in September, and when were those orders placed?",
]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    parent_id: str | None = None
    simulate: str | None = None


def _recorded_cases(settings: Settings) -> list[dict[str, Any]]:
    index = REPORTS_DIR / "index.json"
    if not index.is_file():
        return []
    try:
        cases = json.loads(index.read_text(encoding="utf-8"))["cases"]
    except (ValueError, KeyError):
        return []
    return [{"case": name, **c, "same_db": c["db"] == settings.db_label} for name, c in cases.items()]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    store = default_store(settings)
    app = FastAPI(title="Business Data Investigator", version=__version__)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/api/config")
    def config() -> dict[str, Any]:
        return {
            **settings.public_summary(),
            "prompt_version": PROMPT_VERSION,
            "app_version": __version__,
            "simulations": SCENARIOS,
            "examples": EXAMPLE_QUESTIONS,
            "recorded_cases": _recorded_cases(settings),
        }

    @app.get("/api/investigations")
    def list_investigations() -> list[dict[str, Any]]:
        return store.list()

    @app.post("/api/investigations")
    def ask(req: AskRequest) -> dict[str, Any]:  # sync def: FastAPI runs it in a worker thread
        try:
            return investigate(req.question, settings=settings, parent_id=req.parent_id,
                               simulate=req.simulate or None, store=store)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _get(inv_id: str) -> dict[str, Any]:
        inv = store.load(inv_id)
        if inv is None:
            raise HTTPException(status_code=404, detail=f"no investigation {inv_id!r}")
        return inv

    @app.get("/api/investigations/{inv_id}")
    def get_investigation(inv_id: str) -> dict[str, Any]:
        return _get(inv_id)

    @app.get("/api/investigations/{inv_id}/export.md")
    def export_md(inv_id: str) -> PlainTextResponse:
        inv = _get(inv_id)
        return PlainTextResponse(render_markdown(inv), media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{inv_id}.md"'})

    @app.get("/api/investigations/{inv_id}/export.json")
    def export_json(inv_id: str) -> JSONResponse:
        return JSONResponse(_get(inv_id), headers={"Content-Disposition": f'attachment; filename="{inv_id}.json"'})

    return app


app = create_app()
