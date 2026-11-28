"""Append-only event log per debate. The SSE endpoint and replay both read from it."""

from __future__ import annotations

import json
import threading
from typing import Any

from sqlalchemy import func

from .db import Debate, Event, select, session, utcnow
from .schemas import DebateState

_lock = threading.Lock()


def emit(debate_id: str, type_: str, payload: dict[str, Any] | None = None) -> int:
    with _lock, session() as s:
        seq = (s.exec(select(func.max(Event.seq)).where(Event.debate_id == debate_id)).one() or 0) + 1
        s.add(Event(debate_id=debate_id, seq=seq, type=type_, payload_json=json.dumps(payload or {})))
        s.commit()
    return seq


def events_after(debate_id: str, after: int = 0) -> list[Event]:
    with session() as s:
        return list(
            s.exec(
                select(Event).where(Event.debate_id == debate_id, Event.seq > after).order_by(Event.seq)
            ).all()
        )


def save_state(state: DebateState) -> None:
    with session() as s:
        row = s.get(Debate, state.id)
        if row is None:
            return
        row.state_json = state.model_dump_json()
        row.status = state.status
        if state.status in ("done", "error") and row.finished_at is None:
            row.finished_at = utcnow()
        s.add(row)
        s.commit()


def load_state(debate_id: str) -> DebateState | None:
    with session() as s:
        row = s.get(Debate, debate_id)
        if row is None:
            return None
        return DebateState.model_validate_json(row.state_json)
