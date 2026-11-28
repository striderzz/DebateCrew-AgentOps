"""SQLite persistence (SQLModel)."""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from sqlalchemy import Column, Text
from sqlmodel import Field, Session, SQLModel, create_engine, select

from .config import DB_PATH


def utcnow() -> datetime:
    return datetime.now(UTC)


class Debate(SQLModel, table=True):
    id: str = Field(primary_key=True)
    motion: str
    status: str = "queued"
    state_json: str = Field(default="{}", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow, index=True)
    finished_at: datetime | None = None


class Event(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    debate_id: str = Field(index=True)
    seq: int
    type: str
    payload_json: str = Field(default="{}", sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class LedgerEntry(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    debate_id: str | None = Field(default=None, index=True)
    role: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    web_searches: int = 0
    cost_usd: float | None = None
    latency_ms: int = 0
    stop_reason: str = ""
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Upload(SQLModel, table=True):
    id: str = Field(primary_key=True)
    filename: str
    text: str = Field(sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


_engine_url: str | None = None
_engines: dict[str, object] = {}
_engine_lock = threading.Lock()


def _engine_for(url: str):
    with _engine_lock:  # debates and eval workers start in parallel threads
        if url not in _engines:
            eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
            SQLModel.metadata.create_all(eng)
            _engines[url] = eng
        return _engines[url]


def get_engine():
    url = _engine_url or f"sqlite:///{DB_PATH}"
    if url.startswith("sqlite:///") and ":memory:" not in url:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return _engine_for(url)


def use_database(url: str) -> None:
    """Point the app at another database (tests use a temp file)."""
    global _engine_url
    _engine_url = url


def session() -> Session:
    return Session(get_engine())


__all__ = ["Debate", "Event", "LedgerEntry", "Upload", "session", "select", "use_database", "utcnow"]
