"use client";

import { Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { PageTitle } from "@/components/Shell";
import { Card, cx, Empty, SideDot } from "@/components/ui";
import { api, pct, SIDE_LABEL, usd } from "@/lib/api";
import type { DebateListItem } from "@/lib/types";

const fmt = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });

export default function History() {
  const [items, setItems] = useState<DebateListItem[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<DebateListItem[]>("/api/debates").then(setItems).catch((e) => setError((e as Error).message));
  }, []);

  const done = items?.filter((i) => i.status === "done") ?? [];
  const spent = done.reduce((a, i) => a + (i.cost_usd ?? 0), 0);
  const checked = done.filter((i) => i.swap_consistent !== null);
  const consistent = checked.filter((i) => i.swap_consistent).length;

  return (
    <>
      <PageTitle title="History" sub="Every debate is stored with its full event log, so you can open the result or replay it turn by turn." />

      {items && items.length > 0 && (
        <div className="mb-6 grid grid-cols-2 gap-4 md:grid-cols-4">
          {[
            { label: "Debates", value: String(items.length) },
            { label: "Finished", value: String(done.length) },
            { label: "Swap-consistent verdicts", value: checked.length ? `${consistent} of ${checked.length}` : "—" },
            { label: "Total spend", value: usd(spent, 2) },
          ].map((s) => (
            <Card key={s.label} className="p-5">
              <p className="text-[12px] text-muted">{s.label}</p>
              <p className="tabular mt-2 text-[28px] leading-none font-medium">{s.value}</p>
            </Card>
          ))}
        </div>
      )}

      <Card className="overflow-hidden">
        {error && <p className="p-5 text-[13px] text-bad">{error}</p>}
        {items && items.length === 0 && (
          <Empty title="No debates yet">
            <Link href="/" className="underline underline-offset-4">
              Start one
            </Link>{" "}
            and it will show up here.
          </Empty>
        )}
        {items && items.length > 0 && (
          <div className="overflow-x-auto">
            <table className="tabular w-full min-w-[760px] text-[13px]">
              <thead>
                <tr className="border-b border-line text-left text-[12px] text-muted">
                  <th className="px-5 py-3 font-normal">Motion</th>
                  <th className="py-3 font-normal">Verdict</th>
                  <th className="py-3 text-right font-normal">Confidence</th>
                  <th className="py-3 pl-6 font-normal">Swap check</th>
                  <th className="py-3 text-right font-normal">Cost</th>
                  <th className="py-3 pl-6 font-normal">Date</th>
                  <th className="px-5 py-3" />
                </tr>
              </thead>
              <tbody>
                {items.map((d) => (
                  <tr key={d.id} className="group border-b border-line transition-colors duration-150 last:border-b-0 hover:bg-page">
                    <td className="max-w-[420px] px-5 py-3">
                      <Link href={`/debates/${d.id}`} className="line-clamp-2 text-[14px] text-ink hover:underline hover:underline-offset-4">
                        {d.motion}
                      </Link>
                    </td>
                    <td className="py-3">
                      {d.status === "done" && d.winner ? (
                        <span className="flex items-center gap-2">
                          <SideDot side={d.winner} />
                          {SIDE_LABEL[d.winner]}
                        </span>
                      ) : (
                        <span className={cx(d.status === "error" ? "text-bad" : "text-muted")}>
                          {d.status === "error" ? "Failed" : "Running"}
                        </span>
                      )}
                    </td>
                    <td className="py-3 text-right font-mono">{pct(d.confidence)}</td>
                    <td className="py-3 pl-6">
                      {d.swap_consistent === null ? (
                        <span className="text-muted">—</span>
                      ) : d.swap_consistent ? (
                        <span className="text-good">Consistent</span>
                      ) : (
                        <span className="text-warn">Flipped</span>
                      )}
                    </td>
                    <td className="py-3 text-right font-mono">{usd(d.cost_usd)}</td>
                    <td className="py-3 pl-6 text-ink-2">{fmt.format(new Date(d.created_at))}</td>
                    <td className="px-5 py-3 text-right">
                      {d.status === "done" && (
                        <Link
                          href={`/debates/${d.id}?replay=1`}
                          className="inline-flex items-center gap-1 rounded-md px-2 py-1 text-ink-2 hover:bg-raised hover:text-ink"
                        >
                          <Play size={14} strokeWidth={1.5} />
                          Replay
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}
