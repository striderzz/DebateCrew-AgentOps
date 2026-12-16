"use client";

import { useEffect, useState } from "react";

import { PageTitle } from "@/components/Shell";
import { Card, CardHeader, cx, Empty, SideDot } from "@/components/ui";
import { api, pct, SHOWCASE, SIDE_LABEL, usd } from "@/lib/api";
import type { Winner } from "@/lib/types";

interface JudgeMetrics {
  factual_accuracy: number | null;
  factual_n: number;
  swap_consistency: number | null;
  swap_n: number;
  mean_confidence: number | null;
  judge_cost_per_debate: number | null;
}

interface EvalRow {
  id: string;
  kind: "factual" | "decision";
  motion: string;
  correct: "pro" | "con" | null;
  cost_usd: number | null;
  latency_s: number | null;
  flags: { unsupported: number; uncited: number; supported: number };
  judges: Record<string, { winner: Winner; swap_winner: Winner | null; confidence: number }>;
  error?: string;
}

interface EvalReport {
  available: boolean;
  run_at?: string;
  motions?: number;
  rounds?: number;
  models?: Record<string, string>;
  judges?: Record<string, JudgeMetrics>;
  debate?: {
    cost_mean: number | null;
    cost_total: number | null;
    latency_p50_s: number | null;
    latency_p95_s: number | null;
    unsupported_rate: number | null;
    uncited_rate: number | null;
    failed: number;
  };
  cross_judge?: { agreement: number | null; kappa: number | null; pair: string[] };
  rows?: EvalRow[];
}

export default function Evals() {
  const [r, setR] = useState<EvalReport | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<EvalReport>("/api/evals/latest").then(setR).catch((e) => setError((e as Error).message));
  }, []);

  const judgeNames = Object.keys(r?.judges ?? {});

  return (
    <>
      <PageTitle
        title="Evals"
        sub="30 motions run through the full crew. Factual motions have a known correct side, so the judge can be scored; every motion is re-judged with the order flipped."
      />
      {error && <p className="text-[13px] text-bad">{error}</p>}
      {r && !r.available && (
        <Card>
          <Empty title="No eval run yet">
            {SHOWCASE ? (
              "Measured results appear here once an eval run is published."
            ) : (
              <>
                Run <code className="font-mono">python -m evals.run_eval</code> with a Claude key, then reload this page.
              </>
            )}
          </Empty>
        </Card>
      )}
      {r?.available && r.judges && r.debate && (
        <div className="flex flex-col gap-6">
          <p className="font-mono text-[12px] text-muted">
            {r.motions} motions · {r.rounds} rounds · run {r.run_at ? new Date(r.run_at).toLocaleString() : "—"}
          </p>

          <div className="grid gap-4 md:grid-cols-2">
            {judgeNames.map((name) => {
              const m = r.judges![name];
              return (
                <Card key={name}>
                  <CardHeader title={name === r.models?.judge ? "Primary judge" : "Comparison judge"} meta={name} />
                  <dl className="grid grid-cols-3 divide-x divide-line">
                    {[
                      { k: "Factual accuracy", v: pct(m.factual_accuracy), sub: `of ${m.factual_n}` },
                      { k: "Swap consistency", v: pct(m.swap_consistency), sub: `of ${m.swap_n}` },
                      { k: "Judge cost / debate", v: usd(m.judge_cost_per_debate, 3), sub: "both orders" },
                    ].map((x) => (
                      <div key={x.k} className="p-5">
                        <dt className="text-[12px] text-muted">{x.k}</dt>
                        <dd className="tabular mt-2 text-[28px] leading-none font-medium">{x.v}</dd>
                        <dd className="mt-2 font-mono text-[11px] text-muted">{x.sub}</dd>
                      </div>
                    ))}
                  </dl>
                </Card>
              );
            })}
          </div>

          <Card>
            <dl className="grid grid-cols-2 divide-line md:grid-cols-5 md:divide-x">
              {[
                { k: "Cost per debate", v: usd(r.debate.cost_mean, 3) },
                { k: "Latency p50", v: r.debate.latency_p50_s == null ? "—" : `${r.debate.latency_p50_s.toFixed(0)} s` },
                { k: "Latency p95", v: r.debate.latency_p95_s == null ? "—" : `${r.debate.latency_p95_s.toFixed(0)} s` },
                { k: "Claims flagged unsupported", v: pct(r.debate.unsupported_rate) },
                { k: "Judge agreement", v: pct(r.cross_judge?.agreement) },
              ].map((x) => (
                <div key={x.k} className="p-5">
                  <dt className="text-[12px] text-muted">{x.k}</dt>
                  <dd className="tabular mt-2 text-[22px] leading-none font-medium">{x.v}</dd>
                </div>
              ))}
            </dl>
          </Card>

          <Card className="overflow-hidden">
            <CardHeader title="Per motion" meta={`${r.rows?.length ?? 0} rows`} />
            <div className="overflow-x-auto">
              <table className="tabular w-full min-w-[860px] text-[13px]">
                <thead>
                  <tr className="border-b border-line text-left text-[12px] text-muted">
                    <th className="px-5 py-2 font-normal">Motion</th>
                    <th className="py-2 font-normal">Truth</th>
                    {judgeNames.map((j) => (
                      <th key={j} className="py-2 font-normal">
                        {j}
                      </th>
                    ))}
                    <th className="py-2 text-right font-normal">Cost</th>
                    <th className="px-5 py-2 text-right font-normal">Time</th>
                  </tr>
                </thead>
                <tbody>
                  {r.rows?.map((row) => (
                    <tr key={row.id} className="border-b border-line last:border-b-0">
                      <td className="max-w-[360px] px-5 py-2">
                        <span className="mr-2 font-mono text-[11px] text-muted">{row.id}</span>
                        {row.motion}
                      </td>
                      <td className="py-2">{row.correct ? SIDE_LABEL[row.correct] : <span className="text-muted">—</span>}</td>
                      {judgeNames.map((j) => {
                        const v = row.judges[j];
                        if (!v) return <td key={j} className="py-2 text-muted">{row.error ? "failed" : "—"}</td>;
                        const right = row.correct ? v.winner === row.correct : null;
                        return (
                          <td key={j} className="py-2">
                            <span className={cx("flex items-center gap-2", right === false && "text-bad")}>
                              <SideDot side={v.winner} />
                              {SIDE_LABEL[v.winner]}
                              {v.swap_winner && v.swap_winner !== v.winner && <span className="text-warn">flips</span>}
                            </span>
                          </td>
                        );
                      })}
                      <td className="py-2 text-right font-mono">{usd(row.cost_usd, 3)}</td>
                      <td className="px-5 py-2 text-right font-mono">{row.latency_s == null ? "—" : `${row.latency_s.toFixed(0)} s`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}
