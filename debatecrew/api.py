"""FastAPI app: debates, SSE stream, uploads, settings, costs, evals."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy import desc
from sse_starlette.sse import EventSourceResponse

from . import __version__, events, service
from .config import (
    KEY_FIELDS,
    ROLES,
    ROOT,
    RoleModel,
    clear_key,
    key_source,
    load_settings,
    mask,
    save_settings,
)
from .db import Debate, Upload, select, session
from .estimate import estimate
from .llm import ledger
from .memo import render_memo
from .research import extract_text
from .schemas import DebateConfig, DebateState

app = FastAPI(title="DebateCrew AgentOps", version=__version__)
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "version": __version__}


# ---- debates -------------------------------------------------------------
@app.post("/api/debates")
def create(cfg: DebateConfig) -> dict[str, str]:
    return {"id": service.start_debate(cfg)}


@app.post("/api/estimate")
def estimate_cost(cfg: DebateConfig) -> dict[str, Any]:
    return estimate(cfg, load_settings())


@app.get("/api/debates")
def list_debates(limit: int = 50) -> list[dict[str, Any]]:
    with session() as s:
        rows = s.exec(select(Debate).order_by(desc(Debate.created_at)).limit(limit)).all()
    out = []
    for r in rows:
        st = DebateState.model_validate_json(r.state_json)
        out.append({
            "id": r.id,
            "motion": r.motion,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
            "winner": st.verdict.winner if st.verdict else None,
            "confidence": st.verdict.confidence if st.verdict else None,
            "swap_consistent": st.bias.swap_consistent,
            "rounds": st.config.rounds if st.config else None,
            "cost_usd": service.cost_summary(r.id)["total_usd"],
        })
    return out


def _state_or_404(debate_id: str) -> DebateState:
    st = events.load_state(debate_id)
    if st is None:
        raise HTTPException(404, "Debate not found")
    return st


@app.get("/api/debates/{debate_id}")
def get_debate(debate_id: str) -> dict[str, Any]:
    st = _state_or_404(debate_id)
    return {"state": st.model_dump(), "cost": service.cost_summary(debate_id)}


@app.get("/api/debates/{debate_id}/events")
async def stream(debate_id: str, request: Request, after: int = 0) -> EventSourceResponse:
    """Server-sent events for one debate, replayed from the event log.

    A reconnecting browser sends Last-Event-ID, so it resumes instead of starting over.
    """
    _state_or_404(debate_id)
    header = request.headers.get("last-event-id", "")
    start = int(header) if header.isdigit() else after

    async def gen():
        last = start
        while True:
            batch = await asyncio.to_thread(events.events_after, debate_id, last)
            for ev in batch:
                last = ev.seq
                yield {"id": str(ev.seq), "event": ev.type, "data": ev.payload_json}
                if ev.type in ("done", "failed"):
                    return
            await asyncio.sleep(0.3)

    return EventSourceResponse(gen(), ping=15)


@app.get("/api/debates/{debate_id}/memo.md", response_class=PlainTextResponse)
def memo(debate_id: str) -> PlainTextResponse:
    st = _state_or_404(debate_id)
    text = st.memo or render_memo(st, service.cost_summary(debate_id)["total_usd"])
    if not text:
        raise HTTPException(409, "The debate has no verdict yet")
    return PlainTextResponse(
        text, media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="debate-{debate_id}-memo.md"'},
    )


# ---- uploads -------------------------------------------------------------
@app.post("/api/uploads")
async def upload(file: UploadFile = File(...)) -> dict[str, Any]:
    name = Path(file.filename or "document.txt").name
    if not name.lower().endswith((".txt", ".md", ".pdf")):
        raise HTTPException(400, "Upload a .txt, .md or .pdf file")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 5 MB")
    text = extract_text(name, data)
    if not text.strip():
        raise HTTPException(400, "No text could be extracted from this file")
    uid = uuid.uuid4().hex[:12]
    with session() as s:
        s.add(Upload(id=uid, filename=name, text=text))
        s.commit()
    return {"id": uid, "filename": name, "chars": len(text)}


# ---- settings ------------------------------------------------------------
class SettingsUpdate(BaseModel):
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    custom_base_url: str | None = None
    custom_api_key: str | None = None
    monthly_budget_usd: float | None = None
    models: dict[str, RoleModel] | None = None


def _public_settings() -> dict[str, Any]:
    s = load_settings()
    return {
        "anthropic_api_key": mask(s.anthropic_api_key),
        "openai_api_key": mask(s.openai_api_key),
        "custom_api_key": mask(s.custom_api_key),
        "custom_base_url": s.custom_base_url,
        "monthly_budget_usd": s.monthly_budget_usd,
        "models": {r: s.models[r].model_dump() for r in ROLES},
        "key_sources": {p: key_source(p) for p in KEY_FIELDS},
    }


@app.get("/api/settings")
def get_settings() -> dict[str, Any]:
    return _public_settings()


@app.put("/api/settings")
def put_settings(update: SettingsUpdate) -> dict[str, Any]:
    data = update.model_dump(exclude_none=True)
    if "models" in data:
        data["models"] = {k: v for k, v in data["models"].items() if k in ROLES}
    save_settings(data)
    return _public_settings()


class TestRequest(BaseModel):
    provider: str
    api_key: str | None = None  # test this key instead of the saved one
    base_url: str | None = None


def _check_key(provider: str, key: str, base: str) -> dict[str, Any]:
    """Check a key by listing models. This costs no tokens."""
    if provider not in KEY_FIELDS:
        raise HTTPException(400, "Unknown provider")
    try:
        if provider == "anthropic":
            import anthropic

            if not key:
                return {"ok": False, "message": "No Anthropic key set"}
            page = anthropic.Anthropic(api_key=key, max_retries=0, timeout=20).models.list(limit=20)
            return {"ok": True, "message": "Connected", "models": [m.id for m in page.data]}
        import openai

        if provider == "openai" and not key:
            return {"ok": False, "message": "No OpenAI key set"}
        if provider == "custom" and not base:
            return {"ok": False, "message": "No base URL set"}
        client = openai.OpenAI(api_key=key or "not-needed", base_url=base or None, max_retries=0, timeout=20)
        return {"ok": True, "message": "Connected", "models": [m.id for m in list(client.models.list())[:20]]}
    except Exception as exc:  # report the provider's error text, never the key
        name = type(exc).__name__
        if name == "AuthenticationError":
            return {"ok": False, "message": "This key was rejected by the provider (401). Check that it is complete."}
        if name == "PermissionDeniedError":
            return {"ok": False, "message": "This key has no access to the models API (403)."}
        if name in ("APIConnectionError", "APITimeoutError"):
            return {"ok": False, "message": "Could not reach the provider. Check the network or the base URL."}
        text = str(exc)[:200]
        if key:
            text = text.replace(key, "••••")
        return {"ok": False, "message": f"{type(exc).__name__}: {text}"}


def _saved_key(provider: str) -> tuple[str, str]:
    s = load_settings()
    return s.key_for(provider), s.custom_base_url


@app.post("/api/settings/test")
def test_connection(req: TestRequest) -> dict[str, Any]:
    key, base = _saved_key(req.provider) if req.provider in KEY_FIELDS else ("", "")
    return _check_key(req.provider, req.api_key or key, req.base_url or base)


@app.post("/api/settings/keys/{provider}")
def save_key(provider: str, req: TestRequest) -> dict[str, Any]:
    """Test a new key and save it only if it works. Takes effect on the next debate, no restart."""
    if provider not in KEY_FIELDS:
        raise HTTPException(400, "Unknown provider")
    saved_key, saved_base = _saved_key(provider)
    key = (req.api_key or "").strip() or saved_key
    base = (req.base_url or "").strip() or saved_base
    result = _check_key(provider, key, base)
    if result["ok"]:
        update: dict[str, Any] = {KEY_FIELDS[provider][0]: key}
        if provider == "custom":
            update["custom_base_url"] = base
        save_settings(update)
    return {**result, "saved": result["ok"], "settings": _public_settings()}


@app.delete("/api/settings/keys/{provider}")
def delete_key(provider: str) -> dict[str, Any]:
    if provider not in KEY_FIELDS:
        raise HTTPException(400, "Unknown provider")
    clear_key(provider)
    return _public_settings()


# ---- costs and evals -----------------------------------------------------
@app.get("/api/costs")
def costs() -> dict[str, Any]:
    s = load_settings()
    return {"month_spend_usd": ledger.month_spend(), "monthly_budget_usd": s.monthly_budget_usd}


@app.get("/api/evals/latest")
def latest_eval() -> dict[str, Any]:
    path = ROOT / "evals" / "results" / "latest.json"
    if not path.exists():
        return {"available": False}
    return {"available": True, **json.loads(path.read_text(encoding="utf-8"))}
