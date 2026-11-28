"""Pre-run cost estimate shown on the New debate form.

Uses the average tokens per call per role from the ledger once there is real
history; until then it falls back to rough starting assumptions. The dashboard
labels the number as an estimate either way.
"""

from __future__ import annotations

from sqlalchemy import func

from . import pricing
from .config import Settings
from .db import LedgerEntry, select, session
from .schemas import DebateConfig

# (input tokens, output tokens, web searches) per call, before any history exists.
DEFAULT_PER_CALL = {
    "research": (15_000, 1_500, 3),
    "debater": (4_000, 1_000, 0),
    "judge": (9_000, 5_000, 0),
    "panel": (9_000, 3_000, 0),
}
MIN_HISTORY_CALLS = 6


def _history() -> dict[str, tuple[float, float, float]]:
    with session() as s:
        rows = s.exec(
            select(LedgerEntry.role, func.count(), func.avg(LedgerEntry.input_tokens),
                   func.avg(LedgerEntry.output_tokens), func.avg(LedgerEntry.web_searches))
            .where(~LedgerEntry.model.startswith("fake"))
            .group_by(LedgerEntry.role)
        ).all()
    return {role: (i, o, w) for role, n, i, o, w in rows if n >= MIN_HISTORY_CALLS}


def estimate(cfg: DebateConfig, settings: Settings) -> dict:
    hist = _history()
    calls = {
        "research": 1 if cfg.research == "web" else 0,
        "debater": 2 * cfg.rounds,
        "judge": 1 + (1 if cfg.position_swap else 0),
        "panel": 1 if cfg.judge_panel else 0,
    }
    model_of = {
        "research": settings.models["researcher"].model,
        "debater": settings.models["debater"].model,
        "judge": settings.models["judge"].model,
        "panel": settings.models["panel_judge"].model,
    }
    total: float | None = 0.0
    lines = []
    for role, n in calls.items():
        if not n:
            continue
        i, o, w = hist.get(role, DEFAULT_PER_CALL[role])
        c = pricing.cost_usd(model_of[role], int(i * n), int(o * n), round(w * n))
        lines.append({"role": role, "calls": n, "model": model_of[role], "cost_usd": c})
        total = None if (c is None or total is None) else total + c
    return {"total_usd": total, "lines": lines, "from_history": bool(hist)}
