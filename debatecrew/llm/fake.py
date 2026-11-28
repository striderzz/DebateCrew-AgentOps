"""Deterministic fake LLM for tests, CI and keyless demos.

It answers by role tag, returns schema-valid JSON for structured calls, and
its judge actually reads the transcript it is given (more sourced claims wins),
so the position-swap check is exercised for real rather than hard-coded.
"""

from __future__ import annotations

import json
import re
import time

from .base import Citation, LLMRequest, LLMResult

FAKE_SOURCES = [
    Citation("https://example.org/study-a", "Field study A", "Teams that adopted the change shipped 12% faster."),
    Citation("https://example.org/survey-b", "Industry survey B", "41% of respondents reported higher costs."),
    Citation("https://example.org/report-c", "Analyst report C", "Migration risk was the most cited concern."),
]


def _all_text(req: LLMRequest) -> str:
    return req.system + "\n" + "\n".join(str(m.get("content", "")) for m in req.messages)


def _section(text: str, label: str) -> str:
    """Text of every block under a '### Debater X' heading."""
    parts = re.findall(rf"### Debater {label}[^\n]*\n(.*?)(?=\n### |\Z)", text, flags=re.S)
    return "\n".join(parts)


def _debater(tag: str) -> str:
    _, side, rnd = (tag.split(":") + ["", ""])[:3]
    if side == "pro":
        return (
            f"In this {rnd} I argue for the motion. Evidence shows teams shipped 12% faster [S1]. "
            "Analysts also expect the benefit to compound over time [S3]. "
            "The other side underestimates how quickly the investment pays back."
        )
    return (
        f"In this {rnd} I argue against the motion. 41% of teams reported higher costs [S2]. "
        "Every migration brings a hidden tax on the team. "
        "The other side ignores the switching risk."
    )


def _judge(req: LLMRequest) -> str:
    text = _all_text(req)
    a_cites = len(re.findall(r"\[S\d+\]", _section(text, "A")))
    b_cites = len(re.findall(r"\[S\d+\]", _section(text, "B")))
    winner = "A" if a_cites > b_cites else "B" if b_cites > a_cites else "tie"

    def scores(n: int) -> dict:
        return {
            "argument_strength": min(10, 5 + n // 2),
            "evidence_quality": min(10, 4 + n),
            "rebuttal": 6,
            "fallacies": [] if n > 2 else ["appeal to intuition"],
            "fallacy_penalty": 0 if n > 2 else 1,
        }

    flags = []
    for tid in sorted(set(re.findall(r"\[turn ([AB]-r\d+)\]", text))):
        sec = _section(text, tid[0])
        cited = sorted(set(re.findall(r"\[(S\d+)\]", sec)))
        status = "supported" if cited else "uncited"
        flags.append({"turn_id": tid, "claim": "Main factual claim of the turn", "cited_sources": cited,
                      "status": status, "note": "Checked against the evidence pack."})
    return json.dumps(
        {
            "claim_flags": flags,
            "debater_a": scores(a_cites),
            "debater_b": scores(b_cites),
            "winner": winner,
            "confidence": 0.7 if winner != "tie" else 0.5,
            "rationale": f"Debater A cited {a_cites} sources and Debater B cited {b_cites}; "
            "the better-sourced case is more persuasive.",
            "decisive_points": ["Quality of cited evidence", "Handling of switching costs"],
            "recommendation": "Proceed with a staged rollout and review costs after one quarter [S1].",
            "risks": ["Higher running costs [S2]", "Migration risk [S3]"],
            "would_change": ["A cost study showing payback beyond 18 months"],
        }
    )






class FakeProvider:
    name = "fake"

    def __init__(self, latency_ms: int = 0):
        self.latency_ms = latency_ms
        self.calls: list[LLMRequest] = []

    def complete(self, req: LLMRequest) -> LLMResult:
        self.calls.append(req)
        if self.latency_ms:
            time.sleep(self.latency_ms / 1000)
        tag = req.tag
        citations: list[Citation] = []
        if tag.startswith("research"):
            text = "Evidence gathered from three sources [S1][S2][S3]."
            citations = list(FAKE_SOURCES)
        elif tag.startswith("debater"):
            text = _debater(tag)
        elif tag.startswith(("judge", "panel")):
            text = _judge(req)
        else:
            text = "ok"
        in_tok = max(1, len(_all_text(req)) // 4)
        return LLMResult(
            text=text,
            model=req.model if req.model.startswith("fake") else f"fake-{req.model}",
            provider=self.name,
            input_tokens=in_tok,
            output_tokens=max(1, len(text) // 4),
            latency_ms=self.latency_ms,
            web_searches=1 if citations else 0,
            citations=citations,
        )
