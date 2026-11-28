"""Bias controls: anonymized ordering for the judge, swap consistency and panel agreement."""

from __future__ import annotations

import re
from collections.abc import Sequence

from .schemas import JudgeVerdict, ResolvedVerdict, Turn


def ordering(order: str) -> tuple[dict[str, str], dict[str, str]]:
    """Return (labels side->A/B, inverse A/B->side) for an ordering.

    ``pro_first``: the Proponent is Debater A and speaks first in each round.
    ``con_first``: the Opponent is Debater A and speaks first in each round.
    """
    if order == "pro_first":
        labels = {"pro": "Debater A", "con": "Debater B"}
    else:
        labels = {"con": "Debater A", "pro": "Debater B"}
    inverse = {v.split()[-1]: k for k, v in labels.items()}
    return labels, inverse


def ordered_turns(turns: list[Turn], order: str) -> list[Turn]:
    """Present turns round by round with Debater A first in every round."""
    first = "pro" if order == "pro_first" else "con"
    return sorted(turns, key=lambda t: (t.round, 0 if t.side == first else 1))


def resolve(v: JudgeVerdict, order: str, judge_model: str) -> ResolvedVerdict:
    _, inverse = ordering(order)
    a_side = inverse["A"]
    pro = v.debater_a if a_side == "pro" else v.debater_b
    con = v.debater_b if a_side == "pro" else v.debater_a
    winner = "tie" if v.winner == "tie" else inverse[v.winner]
    flags = []
    for f in v.claim_flags:
        m = re.match(r"\s*([AB])-r(\d+)", f.turn_id)
        tid = f"r{m.group(2)}-{inverse[m.group(1)]}" if m else f.turn_id
        flags.append(f.model_copy(update={"turn_id": tid}))
    return ResolvedVerdict(
        claim_flags=flags,
        recommendation=v.recommendation,
        risks=v.risks,
        would_change=v.would_change,
        judge_model=judge_model,
        order=order,
        pro=pro,
        con=con,
        winner=winner,
        confidence=v.confidence,
        rationale=v.rationale,
        decisive_points=v.decisive_points,
    )


def agreement(primary: ResolvedVerdict, others: Sequence[ResolvedVerdict]) -> float | None:
    if not others:
        return None
    return sum(o.winner == primary.winner for o in others) / len(others)


def cohen_kappa(a: Sequence[str], b: Sequence[str]) -> float | None:
    """Cohen's kappa for two raters over the same items (labels like pro/con/tie)."""
    if len(a) != len(b) or not a:
        return None
    n = len(a)
    labels = set(a) | set(b)
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pe = sum((a.count(lab) / n) * (b.count(lab) / n) for lab in labels)
    if pe == 1:
        return 1.0 if po == 1 else 0.0
    return (po - pe) / (1 - pe)
