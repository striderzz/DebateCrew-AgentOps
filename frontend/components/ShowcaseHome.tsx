"use client";

import { CodeXml, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { ScoreMirror } from "@/components/debate";
import { PageTitle } from "@/components/Shell";
import { Card, CardHeader, Empty, SideDot } from "@/components/ui";
import { api, pct, REPO_URL, SIDE_LABEL } from "@/lib/api";
import type { DebateListItem, DebateState, Verdict } from "@/lib/types";

const STEPS = [
  { name: "Researcher", job: "Builds a numbered evidence pack from the web or from files" },
  { name: "Proponent and Opponent", job: "Argue opening, rebuttal and closing rounds, citing the pack" },
  { name: "Judge", job: "Fact-checks each claim, scores both sides, writes the memo" },
  { name: "Bias check", job: "The judge scores again with names hidden and the order flipped" },
];

const RUN_IT = `git clone ${REPO_URL}
cd DebateCrew-AgentOps
docker compose up --build`;

const primary =
  "inline-flex h-9 items-center gap-2 rounded-lg bg-ink px-4 text-[14px] font-medium text-white transition-colors duration-150 hover:bg-[#2a2a2a]";
const secondary =
  "inline-flex h-9 items-center gap-2 rounded-lg border border-line-strong bg-card px-4 text-[14px] font-medium transition-colors duration-150 hover:bg-raised";

export function ShowcaseHome() {
  const [items, setItems] = useState<DebateListItem[] | null>(null);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<DebateListItem[]>("/api/debates")
      .then(async (list) => {
        setItems(list);
        if (!list.length) return;
        const { state } = await api<{ state: DebateState }>(`/api/debates/${list[0].id}`);
        setVerdict(state.verdict);
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  const featured = items?.[0];

  return (
    <>
      <PageTitle
        title="Stress-test a decision"
        sub="Two agents argue a motion over several rounds, citing evidence. A judge fact-checks them, scores both sides and writes a decision memo. This site replays recorded runs."
        action={
          <a href={REPO_URL} className={secondary}>
            <CodeXml size={16} strokeWidth={1.5} />
            Source code
          </a>
        }
      />

      {error && <p className="mb-4 text-[13px] text-bad">{error}</p>}

      {featured && (
        <Card className="mb-6 overflow-hidden">
          <div className="p-6 lg:p-8">
            <p className="text-[12px] text-muted">Latest debate</p>
            <h2 className="mt-1 max-w-3xl text-[22px] leading-[1.3] font-normal">{featured.motion}</h2>
            {verdict && (
              <>
                <p className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px]">
                  <span className="flex items-center gap-2 font-medium">
                    <SideDot side={verdict.winner} />
                    {verdict.winner === "tie" ? "A tie" : `${SIDE_LABEL[verdict.winner]} wins`}
                  </span>
                  <span className="tabular font-mono text-[13px] text-ink-2">confidence {pct(verdict.confidence)}</span>
                  <span className="font-mono text-[12px] text-muted">judge {verdict.judge_model}</span>
                </p>
                <div className="mt-6 max-w-3xl">
                  <ScoreMirror v={verdict} />
                </div>
              </>
            )}
            <div className="mt-8 flex flex-wrap gap-2">
              <Link href={`/debates/${featured.id}?replay=1`} className={primary}>
                <Play size={16} strokeWidth={1.5} />
                Replay this debate
              </Link>
              <Link href={`/debates/${featured.id}`} className={secondary}>
                Read the verdict
              </Link>
            </div>
          </div>
        </Card>
      )}

      {items && (
        <Card className="mb-6 overflow-hidden">
          <CardHeader title="Recorded debates" meta={items.length ? String(items.length) : undefined} />
          {items.length === 0 ? (
            <Empty title="No recorded debates yet">Recorded runs appear here once they are published.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {items.map((d) => (
                <li key={d.id}>
                  <Link
                    href={`/debates/${d.id}`}
                    className="grid gap-x-6 gap-y-1 px-5 py-4 transition-colors duration-150 hover:bg-page md:grid-cols-[minmax(0,1fr)_128px_64px_128px] md:items-center"
                  >
                    <span className="text-[14px]">{d.motion}</span>
                    <span className="flex items-center gap-2 text-[13px]">
                      {d.winner && <SideDot side={d.winner} />}
                      {d.winner ? SIDE_LABEL[d.winner] : "—"}
                    </span>
                    <span className="tabular font-mono text-[13px] text-ink-2 md:text-right">{pct(d.confidence)}</span>
                    <span className="text-[13px] text-muted">
                      {d.swap_consistent === null ? "Swap check off" : d.swap_consistent ? "Held on swap" : "Flipped on swap"}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="How a debate runs" />
          <ol>
            {STEPS.map((s, i) => (
              <li key={s.name} className="flex gap-3 border-b border-line px-5 py-4 last:border-b-0">
                <span className="tabular w-4 pt-px font-mono text-[12px] text-muted">{i + 1}</span>
                <div>
                  <p className="text-[14px] font-medium">{s.name}</p>
                  <p className="mt-1 text-[13px] text-ink-2">{s.job}</p>
                </div>
              </li>
            ))}
          </ol>
        </Card>
        <Card>
          <CardHeader title="Run it on your own motion" />
          <div className="p-5">
            <p className="text-[13px] text-ink-2">
              Live debates run on your machine with your own API key, so this public site never holds one.
            </p>
            <pre className="mt-4 overflow-x-auto rounded-lg bg-raised p-4 font-mono text-[12px] leading-5">{RUN_IT}</pre>
            <p className="mt-4 text-[13px] text-ink-2">
              Then open localhost:3000 and add your key in Settings.
            </p>
          </div>
        </Card>
      </div>
    </>
  );
}
