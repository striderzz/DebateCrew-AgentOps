"""Token and cost ledger with a monthly budget cap."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func

from .. import pricing
from ..db import LedgerEntry, select, session, utcnow
from .base import BudgetExceededError, LLMResult


def month_start(now: datetime | None = None) -> datetime:
    now = now or utcnow()
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def month_spend() -> float:
    with session() as s:
        total = s.exec(
            select(func.coalesce(func.sum(LedgerEntry.cost_usd), 0.0)).where(
                LedgerEntry.created_at >= month_start()
            )
        ).one()
    return float(total or 0.0)


def ensure_budget(cap_usd: float) -> None:
    spent = month_spend()
    if cap_usd > 0 and spent >= cap_usd:
        raise BudgetExceededError(
            f"Monthly budget reached: ${spent:.2f} of ${cap_usd:.2f}. Raise it in Settings to continue."
        )


def record(result: LLMResult, role: str, debate_id: str | None) -> LedgerEntry:
    entry = LedgerEntry(
        debate_id=debate_id,
        role=role,
        provider=result.provider,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        web_searches=result.web_searches,
        cost_usd=pricing.cost_usd(result.model, result.input_tokens, result.output_tokens, result.web_searches),
        latency_ms=result.latency_ms,
        stop_reason=result.stop_reason,
    )
    with session() as s:
        s.add(entry)
        s.commit()
        s.refresh(entry)
    return entry


def debate_costs(debate_id: str) -> list[LedgerEntry]:
    with session() as s:
        return list(s.exec(select(LedgerEntry).where(LedgerEntry.debate_id == debate_id)).all())
