"""Run debates in background threads and persist every step."""

from __future__ import annotations

import asyncio
import threading
import traceback
import uuid
from typing import Any

from . import events
from .config import Settings, load_settings
from .db import Debate, Upload, session
from .llm import ledger
from .llm.base import LLMError
from .schemas import DebateConfig, DebateState


def cost_summary(debate_id: str) -> dict[str, Any]:
    rows = ledger.debate_costs(debate_id)
    by_role: dict[str, dict[str, Any]] = {}
    total: float | None = 0.0
    for r in rows:
        d = by_role.setdefault(r.role, {"calls": 0, "input_tokens": 0, "output_tokens": 0, "web_searches": 0,
                                        "cost_usd": 0.0, "latency_ms": 0, "models": []})
        d["calls"] += 1
        d["input_tokens"] += r.input_tokens
        d["output_tokens"] += r.output_tokens
        d["web_searches"] += r.web_searches
        d["latency_ms"] += r.latency_ms
        if r.model not in d["models"]:
            d["models"].append(r.model)
        if r.cost_usd is None:
            d["cost_usd"] = None
            total = None
        elif d["cost_usd"] is not None:
            d["cost_usd"] += r.cost_usd
            if total is not None:
                total += r.cost_usd
    return {
        "total_usd": total if rows else None,
        "input_tokens": sum(r.input_tokens for r in rows),
        "output_tokens": sum(r.output_tokens for r in rows),
        "calls": len(rows),
        "by_role": by_role,
    }


def list_item(row: Debate) -> dict[str, Any]:
    """One row of the history list."""
    st = DebateState.model_validate_json(row.state_json)
    return {
        "id": row.id,
        "motion": row.motion,
        "status": row.status,
        "created_at": row.created_at.isoformat(),
        "winner": st.verdict.winner if st.verdict else None,
        "confidence": st.verdict.confidence if st.verdict else None,
        "swap_consistent": st.bias.swap_consistent,
        "rounds": st.config.rounds if st.config else None,
        "cost_usd": cost_summary(row.id)["total_usd"],
    }


def run_debate(debate_id: str, cfg: DebateConfig, settings: Settings) -> DebateState:
    """Run one debate to completion in the current thread. Used by the API thread and the eval harness."""
    from .flow import DebateFlow  # imported lazily: CrewAI import is slow

    docs: list[tuple[str, str]] = []
    if cfg.research == "uploads" and cfg.upload_ids:
        with session() as s:
            for uid in cfg.upload_ids:
                up = s.get(Upload, uid)
                if up:
                    docs.append((up.filename, up.text))

    flow: DebateFlow | None = None

    def emit(type_: str, payload: dict[str, Any]) -> None:
        events.emit(debate_id, type_, payload)
        if flow is not None:
            events.save_state(flow.state)
        if type_ in ("turn", "verdict", "bias", "sources"):
            events.emit(debate_id, "cost", cost_summary(debate_id))

    try:
        flow = DebateFlow(debate_id, cfg, settings, emit=emit, uploaded_docs=docs)
        asyncio.run(flow.kickoff_async())
        state = flow.state
        from .memo import render_memo

        state.memo = render_memo(state, cost_summary(debate_id)["total_usd"])
        state.status = "done"
        events.save_state(state)
        events.emit(debate_id, "cost", cost_summary(debate_id))
        events.emit(debate_id, "done", {"winner": state.verdict.winner if state.verdict else None})
        return state
    except Exception as exc:  # report every failure to the dashboard, never leave a debate "running"
        state = flow.state if flow is not None else DebateState(id=debate_id, config=cfg)
        state.status = "error"
        state.error = str(exc) if isinstance(exc, LLMError) else f"{type(exc).__name__}: {exc}"
        events.save_state(state)
        events.emit(debate_id, "failed", {"message": state.error})
        if not isinstance(exc, LLMError):
            traceback.print_exc()
        return state


def create_debate(cfg: DebateConfig) -> str:
    debate_id = uuid.uuid4().hex[:12]
    state = DebateState(id=debate_id, config=cfg, status="queued")
    with session() as s:
        s.add(Debate(id=debate_id, motion=cfg.motion, status="queued", state_json=state.model_dump_json()))
        s.commit()
    return debate_id


def start_debate(cfg: DebateConfig, settings: Settings | None = None, background: bool = True) -> str:
    debate_id = create_debate(cfg)
    settings = settings or load_settings()
    events.emit(debate_id, "created", {"motion": cfg.motion})
    if background:
        threading.Thread(target=run_debate, args=(debate_id, cfg, settings), daemon=True).start()
    else:
        run_debate(debate_id, cfg, settings)
    return debate_id
