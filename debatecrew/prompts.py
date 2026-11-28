"""Agent roles and task prompts. Kept in one file so they are easy to review and version."""

from __future__ import annotations

from .schemas import Source, Turn

RESEARCHER = {
    "role": "Evidence researcher",
    "goal": "Find balanced, citable evidence on both sides of a decision or claim",
    "backstory": (
        "You are a research analyst who prepares briefing packs for decision reviews. "
        "You look for primary sources, data and expert analysis, and you include evidence "
        "against the motion as readily as evidence for it."
    ),
}

DEBATER = {
    "pro": {
        "role": "Proponent",
        "goal": "Make the strongest honest case FOR the motion",
        "backstory": (
            "You are a sharp, fair debater assigned to argue for the motion in a decision stress-test. "
            "You argue your assigned side even if you would not choose it yourself, but you never "
            "invent facts or sources."
        ),
    },
    "con": {
        "role": "Opponent",
        "goal": "Make the strongest honest case AGAINST the motion",
        "backstory": (
            "You are a sharp, fair debater assigned to argue against the motion in a decision stress-test. "
            "You argue your assigned side even if you would not choose it yourself, but you never "
            "invent facts or sources."
        ),
    },
}

JUDGE = {
    "role": "Debate judge",
    "goal": (
        "Fact-check both debaters, score them on a fixed rubric, pick the winner on the merits "
        "and advise on the decision"
    ),
    "backstory": (
        "You are an experienced adjudicator. You judge the quality of reasoning and evidence, "
        "not style, length or speaking order. You know that position and verbosity bias are "
        "common judge failures and you guard against both."
    ),
}

ROUND_GUIDE = {
    "opening": "Give your opening case: your two or three strongest arguments, each backed by evidence.",
    "rebuttal": "Rebut the other side's specific claims from the transcript, then reinforce your case.",
    "closing": "Close: say which points you won, which of theirs failed, and why your side should carry the decision.",
}


def evidence_block(sources: list[Source]) -> str:
    if not sources:
        return "No evidence pack is available. Argue from reasoning and widely known facts, and say so."
    return "\n".join(f'[{s.id}] {s.title} ({s.url})\n    "{s.snippet}"' for s in sources)


def transcript_block(turns: list[Turn], labels: dict[str, str] | None = None) -> str:
    """Render the debate so far.

    ``labels`` maps pro/con to anonymous names (Debater A / B). With labels, turn ids are
    anonymized too ("A-r2"), so the judge never sees which side is the Proponent.
    """
    if not turns:
        return "(no turns yet)"
    if labels is None:
        return "\n\n".join(
            f"### {'Proponent' if t.side == 'pro' else 'Opponent'} - round {t.round} ({t.round_name})\n{t.text}"
            for t in turns
        )
    return "\n\n".join(
        f"### {labels[t.side]} - round {t.round} ({t.round_name}) [turn {labels[t.side][-1]}-r{t.round}]\n{t.text}"
        for t in turns
    )


def research_task(motion: str, context: str) -> str:
    return (
        f"Motion: {motion}\n"
        + (f"Context from the user: {context}\n" if context else "")
        + "\nSearch the web for evidence on BOTH sides of this motion. Run focused searches, then write a "
        "short briefing (under 200 words) that cites the sources you found. Prefer data, studies and "
        "primary sources over opinion pieces."
    )


def debater_task(side: str, motion: str, context: str, sources: list[Source], turns: list[Turn],
                 round_no: int, round_label: str) -> str:
    stance = "FOR" if side == "pro" else "AGAINST"
    guide = ROUND_GUIDE["rebuttal" if round_label.startswith("rebuttal") else round_label]
    return (
        f"Motion: {motion}\n"
        + (f"Context: {context}\n" if context else "")
        + f"\nYou argue {stance} the motion. This is round {round_no}: {round_label}.\n{guide}\n\n"
        "Rules:\n"
        "- Cite factual claims with the source id in square brackets, like [S2]. Only cite ids from the "
        "evidence pack, and only for what the snippet actually says.\n"
        "- A claim you cannot source must be framed as reasoning, not as fact.\n"
        "- 150 to 250 words, plain prose, no headings.\n\n"
        f"Evidence pack:\n{evidence_block(sources)}\n\n"
        f"Transcript so far:\n{transcript_block(turns)}"
    )


def judge_task(motion: str, context: str, sources: list[Source], ordered_turns: list[Turn],
               labels: dict[str, str]) -> str:
    return (
        f"Motion: {motion}\n"
        + (f"Context: {context}\n" if context else "")
        + "\nTwo anonymous debaters, A and B, argued this motion. Do three things in one answer.\n\n"
        "1. Fact-check. For every factual claim (skip opinions and pure reasoning) add a claim_flag with the "
        "turn id shown in the transcript (like A-r2), the claim in a few words, the source ids it cites, a "
        "one-sentence note, and a status:\n"
        "   supported = the cited snippet says this; unsupported = it cites a source but the snippet does not "
        "say this; uncited = a factual claim with no citation.\n\n"
        "2. Score each debater:\n"
        "   argument_strength 1-10 (logic, relevance); evidence_quality 1-10 (unsupported or uncited facts "
        "count against); rebuttal 1-10 (how directly they answered the other side); fallacies (name any); "
        "fallacy_penalty 0-5.\n"
        "   Pick the winner (A, B, or tie only if truly even), a confidence from 0 to 1, a rationale of at "
        "most 120 words and two or three decisive points.\n"
        "   Judge the merits. If one side argues for something the evidence or well-established facts "
        "contradict, that side loses however fluent it is. Ignore speaking order and length.\n\n"
        "3. Advise. recommendation: one or two sentences with a clear call on the motion, based on the "
        "debate. risks: two to four short bullets. would_change: one to three things that would reverse "
        "the call. Keep [S#] citations where you use evidence.\n\n"
        f"Evidence pack:\n{evidence_block(sources)}\n\n"
        f"Transcript:\n{transcript_block(ordered_turns, labels)}"
    )
