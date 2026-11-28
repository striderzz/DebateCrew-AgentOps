"""Eval harness: run the motions through the full crew and measure the judge.

    python -m evals.run_eval                       # all 30 motions, settings from .env / Settings page
    python -m evals.run_eval --limit 2             # smoke run
    python -m evals.run_eval --compare-judge claude-opus-5-5
    python -m evals.run_eval --fake                # keyless dry run of the harness itself

Metrics (all measured, nothing is filled in by hand):
- factual accuracy: on motions with a known correct side, did the judge pick that side
- swap consistency: same winner when the transcript is re-judged with the sides anonymized and flipped
- cross-judge agreement and Cohen's kappa between the primary and the comparison judge
- fact-check flag rates, cost per debate, latency p50/p95
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from debatecrew import bias, service  # noqa: E402
from debatecrew.config import RoleModel, Settings, load_settings  # noqa: E402
from debatecrew.llm import ledger  # noqa: E402
from debatecrew.schemas import DebateConfig, DebateState  # noqa: E402

RESULTS = ROOT / "evals" / "results"


def _rejudge(state: DebateState, settings: Settings, model: str) -> tuple[Any, Any]:
    from debatecrew.flow import DebateFlow

    assert state.config is not None
    flow = DebateFlow(state.id, state.config, settings)
    flow.state.sources = state.sources
    flow.state.turns = state.turns
    return asyncio.run(flow.rejudge(RoleModel(provider="anthropic", model=model), "judge_compare"))


def run_one(m: dict, settings: Settings, rounds: int, research: str, compare: str | None, panel: bool) -> dict:
    cfg = DebateConfig(motion=m["motion"], rounds=rounds, research=research, position_swap=True, judge_panel=panel)
    debate_id = service.create_debate(cfg)
    t0 = time.perf_counter()
    state = service.run_debate(debate_id, cfg, settings)
    latency = time.perf_counter() - t0
    row: dict[str, Any] = {
        "id": m["id"], "kind": m["kind"], "motion": m["motion"], "correct": m["correct"], "debate_id": debate_id,
        "latency_s": round(latency, 1), "judges": {}, "flags": {"supported": 0, "unsupported": 0, "uncited": 0},
    }
    if state.status != "done" or state.verdict is None:
        row["error"] = state.error or "no verdict"
        row["cost_usd"] = service.cost_summary(debate_id)["total_usd"]
        return row
    pipeline_cost = service.cost_summary(debate_id)["total_usd"]
    row["cost_usd"] = pipeline_cost
    jm = state.verdict.judge_model
    row["judges"][jm] = {
        "winner": state.verdict.winner, "swap_winner": state.bias.swap_winner, "confidence": state.verdict.confidence,
        "cost_usd": _role_cost(debate_id, "judge"),
    }
    for f in state.verdict.claim_flags:
        row["flags"][f.status] += 1
    if state.bias.panel:
        p = state.bias.panel[0]
        row["panel"] = {"model": p.judge_model, "winner": p.winner}
    if compare:
        try:
            a, b = _rejudge(state, settings, compare)
            row["judges"][compare] = {"winner": a.winner, "swap_winner": b.winner, "confidence": a.confidence,
                                      "cost_usd": _role_cost(debate_id, "judge_compare")}
        except Exception as exc:  # keep the row; the comparison is optional
            row["compare_error"] = f"{type(exc).__name__}: {exc}"
    return row


def _role_cost(debate_id: str, role: str) -> float | None:
    costs = [r.cost_usd for r in ledger.debate_costs(debate_id) if r.role == role]
    return None if any(c is None for c in costs) else round(sum(costs), 5)


def _pctile(xs: list[float], q: float) -> float | None:
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summarize(rows: list[dict], settings: Settings, rounds: int, compare: str | None) -> dict:
    ok = [r for r in rows if "error" not in r]
    judges: dict[str, dict] = {}
    names = [settings.models["judge"].model] + ([compare] if compare else [])
    for j in names:
        have = [r for r in ok if j in r["judges"]]
        fact = [r for r in have if r["correct"]]
        swap = [r for r in have if r["judges"][j]["swap_winner"] is not None]
        costs = [r["judges"][j]["cost_usd"] for r in have if r["judges"][j]["cost_usd"] is not None]
        right = sum(r["judges"][j]["winner"] == r["correct"] for r in fact)
        stable = sum(r["judges"][j]["winner"] == r["judges"][j]["swap_winner"] for r in swap)
        judges[j] = {
            "factual_accuracy": right / len(fact) if fact else None,
            "factual_n": len(fact),
            "swap_consistency": stable / len(swap) if swap else None,
            "swap_n": len(swap),
            "mean_confidence": statistics.mean(r["judges"][j]["confidence"] for r in have) if have else None,
            "judge_cost_per_debate": statistics.mean(costs) if costs else None,
        }
    cross = {"agreement": None, "kappa": None, "pair": names}
    if compare:
        both = [r for r in ok if all(n in r["judges"] for n in names)]
        if both:
            a = [r["judges"][names[0]]["winner"] for r in both]
            b = [r["judges"][names[1]]["winner"] for r in both]
            cross["agreement"] = sum(x == y for x, y in zip(a, b, strict=True)) / len(both)
            cross["kappa"] = bias.cohen_kappa(a, b)
            cross["n"] = len(both)
    panel_rows = [r for r in ok if "panel" in r]
    flags = {k: sum(r["flags"][k] for r in ok) for k in ("supported", "unsupported", "uncited")}
    n_flags = sum(flags.values())
    costs = [r["cost_usd"] for r in ok if r["cost_usd"] is not None]
    lat = [r["latency_s"] for r in ok]
    return {
        "run_at": datetime.now(UTC).isoformat(),
        "motions": len(rows),
        "rounds": rounds,
        "models": {k: v.model for k, v in settings.models.items()},
        "judges": judges,
        "cross_judge": cross,
        "panel": {
            "n": len(panel_rows),
            "agreement": (sum(r["panel"]["winner"] == r["judges"][names[0]]["winner"] for r in panel_rows)
                          / len(panel_rows)) if panel_rows else None,
        },
        "debate": {
            "cost_mean": statistics.mean(costs) if costs else None,
            "cost_total": sum(costs) if costs else None,
            "latency_p50_s": _pctile(lat, 0.5),
            "latency_p95_s": _pctile(lat, 0.95),
            "unsupported_rate": flags["unsupported"] / n_flags if n_flags else None,
            "uncited_rate": flags["uncited"] / n_flags if n_flags else None,
            "claims_checked": n_flags,
            "failed": len(rows) - len(ok),
        },
        "rows": rows,
    }


def to_markdown(s: dict) -> str:
    def p(v: float | None) -> str:
        return "—" if v is None else f"{v:.0%}"

    def d(v: float | None, n: int = 3) -> str:
        return "—" if v is None else f"${v:.{n}f}"

    lines = [f"# Eval run {s['run_at'][:16]}Z", "",
             f"{s['motions']} motions, {s['rounds']} rounds, debaters `{s['models']['debater']}`.", "",
             "| Judge | Factual accuracy | Swap consistency | Mean confidence | Judge cost / debate |",
             "|---|---:|---:|---:|---:|"]
    for name, m in s["judges"].items():
        lines.append(f"| `{name}` | {p(m['factual_accuracy'])} (n={m['factual_n']}) | {p(m['swap_consistency'])} "
                     f"(n={m['swap_n']}) | {p(m['mean_confidence'])} | {d(m['judge_cost_per_debate'])} |")
    db = s["debate"]
    lines += ["", "| Metric | Value |", "|---|---:|",
              f"| Cost per debate (full pipeline, primary judge + swap) | {d(db['cost_mean'])} |",
              f"| Total cost of the run | {d(db['cost_total'], 2)} |",
              f"| Latency p50 / p95 | {db['latency_p50_s'] or 0:.0f} s / {db['latency_p95_s'] or 0:.0f} s |",
              f"| Claims checked by the judge | {db['claims_checked']} |",
              f"| Flagged unsupported / uncited | {p(db['unsupported_rate'])} / {p(db['uncited_rate'])} |",
              f"| Cross-judge agreement (kappa) | {p(s['cross_judge']['agreement'])} "
              f"({'—' if s['cross_judge']['kappa'] is None else round(s['cross_judge']['kappa'], 2)}) |",
              f"| Failed debates | {db['failed']} |", ""]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ids", default="", help="comma-separated motion ids")
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--research", default="web", choices=["web", "none"])
    ap.add_argument("--compare-judge", default="claude-opus-5-5", help="'' to skip the ablation")
    ap.add_argument("--panel", action="store_true", help="also run the second-family panel judge")
    ap.add_argument("--concurrency", type=int, default=3)
    ap.add_argument("--fake", action="store_true", help="use the fake LLM (tests the harness, measures nothing)")
    args = ap.parse_args()

    import os

    if args.fake:
        os.environ["DEBATECREW_FAKE_LLM"] = "1"
    settings = load_settings()
    compare = None if args.fake else (args.compare_judge or None)

    motions = json.loads((ROOT / "evals" / "motions.json").read_text(encoding="utf-8"))["motions"]
    if args.ids:
        wanted = set(args.ids.split(","))
        motions = [m for m in motions if m["id"] in wanted]
    if args.limit:
        motions = motions[: args.limit]

    print(f"Running {len(motions)} motions, judge={settings.models['judge'].model}, compare={compare}, "
          f"debater={settings.models['debater'].model}")
    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        futures = [pool.submit(run_one, m, settings, args.rounds, args.research, compare, args.panel) for m in motions]
        for f in futures:
            row = f.result()
            rows.append(row)
            verdicts = ", ".join(f"{k}={v['winner']}/{v['swap_winner']}" for k, v in row["judges"].items())
            print(f"  {row['id']} {row.get('error', verdicts)}  cost={row.get('cost_usd')}  {row['latency_s']}s",
                  flush=True)

    summary = summarize(rows, settings, args.rounds, compare)
    RESULTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M")
    tag = "fake" if args.fake else stamp
    out = json.dumps(summary, indent=2)
    (RESULTS / f"run-{tag}.json").write_text(out, encoding="utf-8")
    (RESULTS / f"run-{tag}.md").write_text(to_markdown(summary), encoding="utf-8")
    if not args.fake:
        (RESULTS / "latest.json").write_text(out, encoding="utf-8")
        (RESULTS / "latest.md").write_text(to_markdown(summary), encoding="utf-8")
    print(to_markdown(summary))


if __name__ == "__main__":
    main()
