"""Pydantic models shared by the flow, the API and the eval harness."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Side = Literal["pro", "con"]
ROUND_NAMES = ["opening", "rebuttal", "closing"]


def round_name(i: int, total: int) -> str:
    """Round 1 is the opening, the last round is the closing, the middle ones are rebuttals."""
    if i == 1:
        return "opening"
    if i == total:
        return "closing"
    return "rebuttal" if total <= 3 else f"rebuttal {i - 1}"


class Source(BaseModel):
    id: str  # "S1"
    url: str
    title: str
    snippet: str
    origin: Literal["web", "upload", "fake"] = "web"


class Turn(BaseModel):
    id: str  # "r1-pro"
    round: int
    round_name: str
    side: Side
    text: str
    cited: list[str] = Field(default_factory=list)


class ClaimFlag(BaseModel):
    turn_id: str  # in the judge's output this is the anonymized id, e.g. "A-r2"; resolved to "r2-pro"
    claim: str
    cited_sources: list[str]
    status: Literal["supported", "unsupported", "uncited"]
    note: str


class SideScores(BaseModel):
    argument_strength: int = Field(ge=1, le=10)
    evidence_quality: int = Field(ge=1, le=10)
    rebuttal: int = Field(ge=1, le=10)
    fallacies: list[str]
    fallacy_penalty: int = Field(ge=0, le=5)


class JudgeVerdict(BaseModel):
    """What the judge returns in one structured call. Sides are anonymized as A and B.

    The judge also does the fact-check (claim_flags) and supplies the memo fields,
    so the crew needs no separate fact-checker or memo-writer agent.
    """

    claim_flags: list[ClaimFlag]
    debater_a: SideScores
    debater_b: SideScores
    winner: Literal["A", "B", "tie"]
    confidence: float = Field(ge=0, le=1)
    rationale: str
    decisive_points: list[str]
    recommendation: str
    risks: list[str]
    would_change: list[str]


class ResolvedVerdict(BaseModel):
    """A judge verdict mapped back from A/B to pro/con."""

    judge_model: str
    order: Literal["pro_first", "con_first"]
    pro: SideScores
    con: SideScores
    winner: Literal["pro", "con", "tie"]
    confidence: float
    rationale: str
    decisive_points: list[str]
    claim_flags: list[ClaimFlag] = Field(default_factory=list)
    recommendation: str = ""
    risks: list[str] = Field(default_factory=list)
    would_change: list[str] = Field(default_factory=list)

    def total(self, side: Side) -> float:
        s = self.pro if side == "pro" else self.con
        return s.argument_strength + s.evidence_quality + s.rebuttal - s.fallacy_penalty


class BiasReport(BaseModel):
    swap_consistent: bool | None = None
    swap_winner: Literal["pro", "con", "tie"] | None = None
    panel: list[ResolvedVerdict] = Field(default_factory=list)
    panel_agreement: float | None = None  # share of panel judges that agree with the primary judge


class DebateConfig(BaseModel):
    motion: str = Field(min_length=8, max_length=500)
    context: str = Field(default="", max_length=4000)
    rounds: int = Field(default=3, ge=2, le=5)
    research: Literal["web", "uploads", "none"] = "web"
    position_swap: bool = True
    judge_panel: bool = False
    upload_ids: list[str] = Field(default_factory=list)


class DebateState(BaseModel):
    """The CrewAI Flow state. Persisted to SQLite after every step."""

    id: str = ""
    config: DebateConfig | None = None
    sources: list[Source] = Field(default_factory=list)
    turns: list[Turn] = Field(default_factory=list)
    verdict: ResolvedVerdict | None = None
    bias: BiasReport = Field(default_factory=BiasReport)
    memo: str = ""
    status: Literal["queued", "running", "done", "error"] = "queued"
    error: str = ""
