import json

import pytest

from debatecrew import bias, pricing, research
from debatecrew.llm.base import Citation, strict_schema
from debatecrew.schemas import ClaimFlag, JudgeVerdict, SideScores, Turn, round_name


def test_pricing_known_and_unknown_models():
    assert pricing.cost_usd("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
    assert pricing.cost_usd("claude-fable-5-2", 10_000, 5_000) == pytest.approx(0.08 + 0.20)
    assert pricing.cost_usd("claude-sonnet-5-5", 0, 0, web_searches=3) == pytest.approx(0.03)
    assert pricing.cost_usd("some-unknown-model", 100, 100) is None
    assert pricing.cost_usd("fake-judge", 100, 100) == 0


def test_round_names():
    assert [round_name(i, 3) for i in (1, 2, 3)] == ["opening", "rebuttal", "closing"]
    assert [round_name(i, 2) for i in (1, 2)] == ["opening", "closing"]
    assert round_name(3, 5) == "rebuttal 2"


def test_strict_schema_closes_every_object_and_drops_constraints():
    schema = strict_schema(JudgeVerdict)
    text = json.dumps(schema)
    assert '"minimum"' not in text and '"maximum"' not in text
    side = schema["$defs"]["SideScores"]
    assert side["additionalProperties"] is False
    assert set(side["required"]) == set(side["properties"])
    assert schema["additionalProperties"] is False


def _scores(a: int) -> SideScores:
    return SideScores(argument_strength=a, evidence_quality=a, rebuttal=a, fallacies=[], fallacy_penalty=0)


def _verdict(winner: str) -> JudgeVerdict:
    return JudgeVerdict(
        claim_flags=[ClaimFlag(turn_id="A-r2", claim="x", cited_sources=["S1"], status="unsupported", note="n")],
        debater_a=_scores(8), debater_b=_scores(5), winner=winner, confidence=0.8, rationale="r",
        decisive_points=["p"], recommendation="go", risks=["r"], would_change=["w"],
    )


def test_resolve_maps_anonymous_sides_back():
    v = bias.resolve(_verdict("A"), "pro_first", "judge-x")
    assert v.winner == "pro" and v.pro.argument_strength == 8
    assert v.claim_flags[0].turn_id == "r2-pro"

    swapped = bias.resolve(_verdict("A"), "con_first", "judge-x")
    assert swapped.winner == "con" and swapped.con.argument_strength == 8
    assert swapped.claim_flags[0].turn_id == "r2-con"
    assert bias.resolve(_verdict("tie"), "con_first", "j").winner == "tie"


def test_ordered_turns_puts_debater_a_first_each_round():
    turns = [Turn(id=f"r{r}-{s}", round=r, round_name="x", side=s, text="t") for r in (1, 2) for s in ("pro", "con")]
    assert [t.id for t in bias.ordered_turns(turns, "con_first")] == ["r1-con", "r1-pro", "r2-con", "r2-pro"]


def test_agreement_and_kappa():
    p = bias.resolve(_verdict("A"), "pro_first", "j")
    q = bias.resolve(_verdict("B"), "pro_first", "j")
    assert bias.agreement(p, [p, q]) == 0.5
    assert bias.agreement(p, []) is None
    assert bias.cohen_kappa(["pro", "con", "pro"], ["pro", "con", "pro"]) == 1.0
    assert bias.cohen_kappa(["pro", "con"], ["con", "pro"]) < 0
    assert bias.cohen_kappa([], []) is None


def test_sources_from_citations_dedupes_and_numbers():
    cites = [Citation("https://a", "A", "short"), Citation("https://b", "B", "bee"),
             Citation("https://a", "A", "a much longer snippet")]
    srcs = research.sources_from_citations(cites)
    assert [s.id for s in srcs] == ["S1", "S2"]
    assert srcs[0].snippet == "a much longer snippet"


def test_sources_from_documents_ranks_relevant_chunks():
    docs = [("notes.md", "Postgres handles relational joins well.\n\nThe weather was nice today."),
            ("other.txt", "MongoDB stores documents. Postgres also has JSONB columns.")]
    srcs = research.sources_from_documents("Should we use Postgres or MongoDB", docs, k=2)
    assert srcs and all(s.origin == "upload" for s in srcs)
    assert "Postgres" in srcs[0].snippet


def test_cited_ids_unique_in_order():
    assert research.cited_ids("a [S2] b [S1] c [S2]") == ["S2", "S1"]
