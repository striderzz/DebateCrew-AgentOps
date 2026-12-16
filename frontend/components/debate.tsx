"use client";

import { Check, ExternalLink, X } from "lucide-react";
import { Fragment, useEffect } from "react";

import { pct, SIDE_LABEL, tokens, usd } from "@/lib/api";
import type { BiasReport, ClaimFlag, CostSummary, SideScores, Source, Turn, Verdict } from "@/lib/types";
import { Card, CardHeader, cx, SideDot } from "./ui";

/* ---------- citation keycaps (the signature detail) ---------- */

export function CiteChip({ id, onOpen, known }: { id: string; onOpen: (id: string) => void; known: boolean }) {
  return (
    <button
      type="button"
      onClick={() => onOpen(id)}
      title={known ? `Open source ${id}` : `${id} is not in the evidence pack`}
      className={cx(
        "mx-0.5 inline-flex h-[18px] -translate-y-px items-center rounded border px-1 align-middle font-mono text-[11px] leading-none",
        "shadow-[inset_0_-1px_0_rgba(23,23,23,0.08)] transition-colors duration-150",
        known
          ? "border-line-strong bg-card text-ink-2 hover:border-ink hover:text-ink"
          : "border-bad/40 bg-card text-bad line-through",
      )}
    >
      {id}
    </button>
  );
}

export function CiteText({ text, onOpen, sourceIds }: { text: string; onOpen: (id: string) => void; sourceIds: Set<string> }) {
  const parts = text.split(/(\[S\d+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = p.match(/^\[(S\d+)\]$/);
        return m ? <CiteChip key={i} id={m[1]} onOpen={onOpen} known={sourceIds.has(m[1])} /> : <Fragment key={i}>{p}</Fragment>;
      })}
    </>
  );
}

/* ---------- round timeline ---------- */

export interface Step {
  key: string;
  label: string;
  sub?: string;
  state: "done" | "active" | "pending" | "skipped";
}

export function Timeline({ steps }: { steps: Step[] }) {
  return (
    <ol className="flex overflow-x-auto rounded-xl border border-line bg-card" aria-label="Debate progress">
      {steps.map((s, i) => (
        <li
          key={s.key}
          className={cx("flex min-w-[132px] flex-1 items-center gap-3 px-4 py-3", i > 0 && "border-l border-line")}
          aria-current={s.state === "active" ? "step" : undefined}
        >
          <span
            className={cx(
              "flex h-5 w-5 shrink-0 items-center justify-center rounded-full border",
              s.state === "done" && "border-ink bg-ink text-white",
              s.state === "active" && "border-ink",
              (s.state === "pending" || s.state === "skipped") && "border-line-strong",
            )}
          >
            {s.state === "done" && <Check size={12} strokeWidth={2} />}
            {s.state === "active" && <span className="h-2 w-2 animate-pulse rounded-full bg-ink" />}
          </span>
          <span className="min-w-0">
            <span className={cx("block truncate text-[13px]", s.state === "pending" || s.state === "skipped" ? "text-muted" : "text-ink")}>
              {s.label}
            </span>
            <span className="block truncate font-mono text-[11px] text-muted">{s.state === "skipped" ? "off" : s.sub}</span>
          </span>
        </li>
      ))}
    </ol>
  );
}

/* ---------- debate columns ---------- */

export function TurnCard({
  turn,
  onOpen,
  sourceIds,
  flags,
}: {
  turn: Turn;
  onOpen: (id: string) => void;
  sourceIds: Set<string>;
  flags: ClaimFlag[];
}) {
  const bad = flags.filter((f) => f.status !== "supported");
  return (
    <article
      className={cx(
        "enter rounded-xl border bg-card p-5",
        turn.side === "pro" ? "border-line border-l-2 border-l-pro" : "border-line border-l-2 border-l-con",
      )}
    >
      <p className="text-[14px] leading-[22px] text-ink">
        <CiteText text={turn.text} onOpen={onOpen} sourceIds={sourceIds} />
      </p>
      <footer className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 font-mono text-[11px] text-muted">
        <span>{turn.cited.length} cited</span>
        <span>{turn.text.split(/\s+/).length} words</span>
        {bad.length > 0 && (
          <span className="text-warn">
            {bad.length} flagged by the judge
          </span>
        )}
      </footer>
    </article>
  );
}

export function PendingTurn({ side }: { side: "pro" | "con" }) {
  return (
    <div className="flex min-h-[120px] items-center gap-2 rounded-xl border border-dashed border-line-strong p-5 text-[13px] text-muted">
      <span className={cx("h-2 w-2 animate-pulse rounded-full", side === "pro" ? "bg-pro" : "bg-con")} />
      {SIDE_LABEL[side]} is writing
    </div>
  );
}

/* ---------- scorecard (the moment) ---------- */

const CRITERIA: { key: keyof SideScores; label: string }[] = [
  { key: "argument_strength", label: "Argument" },
  { key: "evidence_quality", label: "Evidence" },
  { key: "rebuttal", label: "Rebuttal" },
];

function total(s: SideScores) {
  return s.argument_strength + s.evidence_quality + s.rebuttal - s.fallacy_penalty;
}

function MirrorRow({ label, pro, con, max, winner }: { label: string; pro: number; con: number; max: number; winner: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_88px_minmax(0,1fr)] items-center gap-3">
      <div className="flex items-center justify-end gap-3">
        <span className="tabular font-mono text-[13px] text-ink">{pro}</span>
        <div className="flex h-3 w-full max-w-[260px] justify-end overflow-hidden rounded-l-sm bg-raised">
          <div
            className={cx("h-full rounded-l-sm", winner === "pro" ? "bg-pro" : "bg-pro/35")}
            style={{ width: `${(pro / max) * 100}%` }}
          />
        </div>
      </div>
      <span className="text-center text-[12px] text-ink-2">{label}</span>
      <div className="flex items-center gap-3">
        <div className="h-3 w-full max-w-[260px] overflow-hidden rounded-r-sm bg-raised">
          <div
            className={cx("h-full rounded-r-sm", winner === "con" ? "bg-con" : "bg-con/35")}
            style={{ width: `${(con / max) * 100}%` }}
          />
        </div>
        <span className="tabular font-mono text-[13px] text-ink">{con}</span>
      </div>
    </div>
  );
}

export function ScoreMirror({ v }: { v: Verdict }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-[minmax(0,1fr)_88px_minmax(0,1fr)] gap-3 text-[12px] text-ink-2">
        <span className="flex items-center justify-end gap-2">
          Proponent <SideDot side="pro" />
        </span>
        <span />
        <span className="flex items-center gap-2">
          <SideDot side="con" /> Opponent
        </span>
      </div>
      {CRITERIA.map((c) => (
        <MirrorRow key={c.key} label={c.label} pro={v.pro[c.key] as number} con={v.con[c.key] as number} max={10} winner={v.winner} />
      ))}
      <MirrorRow label="Fallacy penalty" pro={v.pro.fallacy_penalty} con={v.con.fallacy_penalty} max={5} winner="none" />
      <div className="mt-2 grid grid-cols-[minmax(0,1fr)_88px_minmax(0,1fr)] items-center gap-3 border-t border-line pt-4">
        <span className="tabular text-right font-mono text-[20px]">{total(v.pro)}</span>
        <span className="text-center text-[12px] text-ink-2">Total of 30</span>
        <span className="tabular font-mono text-[20px]">{total(v.con)}</span>
      </div>
    </div>
  );
}

export function Scorecard({
  v,
  bias,
  swapOn,
  panelOn,
  onOpen,
  sourceIds,
}: {
  v: Verdict;
  bias: BiasReport | null;
  swapOn: boolean;
  panelOn: boolean;
  onOpen: (id: string) => void;
  sourceIds: Set<string>;
}) {
  const winnerText = v.winner === "tie" ? "A tie" : `${SIDE_LABEL[v.winner]} wins`;
  return (
    <Card className="enter overflow-hidden">
      <div className="grid gap-8 p-6 lg:grid-cols-[minmax(0,1fr)_320px] lg:p-8">
        <div>
          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-2">
            <h2 className="flex items-center gap-3 text-[28px] leading-none font-normal">
              <SideDot side={v.winner} />
              {winnerText}
            </h2>
            <span className="tabular font-mono text-[13px] text-ink-2">confidence {pct(v.confidence)}</span>
          </div>
          <p className="mt-2 font-mono text-[12px] text-muted">judge {v.judge_model}</p>

          <div className="mt-8">
            <ScoreMirror v={v} />
          </div>
        </div>

        <div className="flex flex-col gap-4 lg:border-l lg:border-line lg:pl-8">
          <BiasLine
            label="Position-swap check"
            on={swapOn}
            pending={swapOn && bias === null}
            ok={bias?.swap_consistent ?? null}
            okText="Same winner with the order flipped"
            badText={`Flipped order picked ${bias?.swap_winner ? SIDE_LABEL[bias.swap_winner] : "—"}`}
          />
          <BiasLine
            label="Second judge"
            on={panelOn}
            pending={panelOn && bias === null}
            ok={bias?.panel_agreement === null || bias?.panel_agreement === undefined ? null : bias.panel_agreement >= 1}
            okText={`${bias?.panel[0]?.judge_model ?? ""} agrees`}
            badText={`${bias?.panel[0]?.judge_model ?? ""} picked ${bias?.panel[0] ? SIDE_LABEL[bias.panel[0].winner] : "—"}`}
          />
          <div className="border-t border-line pt-4">
            <p className="text-[12px] text-muted">Recommendation</p>
            <p className="mt-1 text-[14px] leading-[22px]">
              <CiteText text={v.recommendation} onOpen={onOpen} sourceIds={sourceIds} />
            </p>
          </div>
        </div>
      </div>

      <div className="grid gap-6 border-t border-line bg-page/60 p-6 md:grid-cols-3 lg:px-8">
        <div className="md:col-span-2">
          <p className="text-[12px] text-muted">Why</p>
          <p className="mt-1 text-[14px] leading-[22px] text-ink">
            <CiteText text={v.rationale} onOpen={onOpen} sourceIds={sourceIds} />
          </p>
        </div>
        <div>
          <p className="text-[12px] text-muted">Decisive points</p>
          <ul className="mt-1 flex flex-col gap-1 text-[14px]">
            {v.decisive_points.map((p) => (
              <li key={p} className="flex gap-2">
                <span className="text-muted">–</span>
                {p}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  );
}

function BiasLine({
  label,
  on,
  pending,
  ok,
  okText,
  badText,
}: {
  label: string;
  on: boolean;
  pending: boolean;
  ok: boolean | null;
  okText: string;
  badText: string;
}) {
  let body: React.ReactNode;
  if (!on) body = <span className="text-muted">Off for this debate</span>;
  else if (pending) body = <span className="text-muted">Running</span>;
  else if (ok === null) body = <span className="text-muted">No result</span>;
  else
    body = (
      <span className={cx("flex items-center gap-2", ok ? "text-good" : "text-warn")}>
        {ok ? <Check size={16} strokeWidth={1.5} /> : <X size={16} strokeWidth={1.5} />}
        <span className="text-ink">{ok ? okText : badText}</span>
      </span>
    );
  return (
    <div>
      <p className="text-[12px] text-muted">{label}</p>
      <div className="mt-1 text-[14px]">{body}</div>
    </div>
  );
}

/* ---------- fact-check flags ---------- */

const FLAG_STYLE = {
  supported: "text-good",
  unsupported: "text-bad",
  uncited: "text-warn",
} as const;

export function FactChecks({ flags, onOpen, sourceIds }: { flags: ClaimFlag[]; onOpen: (id: string) => void; sourceIds: Set<string> }) {
  const counts = { supported: 0, unsupported: 0, uncited: 0 };
  flags.forEach((f) => counts[f.status]++);
  const order = { unsupported: 0, uncited: 1, supported: 2 };
  const sorted = [...flags].sort((a, b) => order[a.status] - order[b.status]);
  return (
    <Card>
      <CardHeader
        title="Fact-check"
        meta={`${counts.supported} supported · ${counts.unsupported} unsupported · ${counts.uncited} uncited`}
      />
      {flags.length === 0 ? (
        <p className="px-5 py-6 text-[13px] text-muted">The judge found no factual claims to check.</p>
      ) : (
        <ul className="max-h-[420px] divide-y divide-line overflow-y-auto">
          {sorted.map((f, i) => (
            <li key={i} className="grid grid-cols-[96px_minmax(0,1fr)] gap-3 px-5 py-3">
              <span className={cx("text-[13px] capitalize", FLAG_STYLE[f.status])}>{f.status}</span>
              <div className="min-w-0">
                <p className="text-[14px]">
                  {f.claim}
                  {f.cited_sources.map((s) => (
                    <CiteChip key={s} id={s} onOpen={onOpen} known={sourceIds.has(s)} />
                  ))}
                </p>
                <p className="mt-1 text-[13px] text-ink-2">{f.note}</p>
                <p className="mt-1 flex items-center gap-2 font-mono text-[11px] text-muted">
                  <SideDot side={f.turn_id.endsWith("pro") ? "pro" : "con"} />
                  {f.turn_id}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/* ---------- cost ---------- */

const ROLE_LABEL: Record<string, string> = { research: "Researcher", debater: "Debaters", judge: "Judge", panel: "Second judge" };

export function CostPanel({ cost }: { cost: CostSummary | null }) {
  const rows = cost ? Object.entries(cost.by_role) : [];
  return (
    <Card>
      <CardHeader title="Cost" meta={cost ? `${cost.calls} calls` : undefined} />
      <table className="tabular w-full text-[13px]">
        <thead>
          <tr className="border-b border-line text-left text-[12px] text-muted">
            <th className="px-5 py-2 font-normal">Agent</th>
            <th className="py-2 text-right font-normal">In</th>
            <th className="py-2 text-right font-normal">Out</th>
            <th className="px-5 py-2 text-right font-normal">Cost</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([role, r]) => (
            <tr key={role} className="border-b border-line">
              <td className="px-5 py-2">
                <span className="block">{ROLE_LABEL[role] ?? role}</span>
                <span className="block truncate font-mono text-[11px] text-muted">
                  {r.models.join(", ")} · ×{r.calls}
                  {r.web_searches ? ` · ${r.web_searches} searches` : ""}
                </span>
              </td>
              <td className="py-2 text-right font-mono text-ink-2">{tokens(r.input_tokens)}</td>
              <td className="py-2 text-right font-mono text-ink-2">{tokens(r.output_tokens)}</td>
              <td className="px-5 py-2 text-right font-mono">{usd(r.cost_usd)}</td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr>
              <td colSpan={4} className="px-5 py-6 text-muted">
                No calls yet
              </td>
            </tr>
          )}
        </tbody>
        {cost && rows.length > 0 && (
          <tfoot>
            <tr>
              <td className="px-5 py-3 font-medium">Total</td>
              <td className="py-3 text-right font-mono text-ink-2">{tokens(cost.input_tokens)}</td>
              <td className="py-3 text-right font-mono text-ink-2">{tokens(cost.output_tokens)}</td>
              <td className="px-5 py-3 text-right font-mono font-medium">{usd(cost.total_usd)}</td>
            </tr>
          </tfoot>
        )}
      </table>
    </Card>
  );
}

/* ---------- evidence drawer ---------- */

export function EvidenceDrawer({
  open,
  onClose,
  sources,
  focus,
  flags,
}: {
  open: boolean;
  onClose: () => void;
  sources: Source[];
  focus: string | null;
  flags: ClaimFlag[];
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    if (focus) document.getElementById(`src-${focus}`)?.scrollIntoView({ block: "nearest" });
    return () => window.removeEventListener("keydown", onKey);
  }, [open, focus, onClose]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-black/20" onClick={onClose}>
      <aside
        role="dialog"
        aria-label="Evidence"
        onClick={(e) => e.stopPropagation()}
        className="drawer-in flex h-full w-full max-w-[440px] flex-col border-l border-line bg-card shadow-[0_8px_24px_rgba(0,0,0,0.06)]"
      >
        <header className="flex h-14 items-center justify-between border-b border-line px-5">
          <h2 className="text-[15px] font-medium">
            Evidence <span className="font-mono text-[12px] text-muted">{sources.length} sources</span>
          </h2>
          <button onClick={onClose} aria-label="Close evidence" className="rounded-md p-1 text-muted hover:bg-raised hover:text-ink">
            <X size={18} strokeWidth={1.5} />
          </button>
        </header>
        {sources.length === 0 ? (
          <p className="p-5 text-[13px] text-muted">This debate ran without an evidence pack.</p>
        ) : (
          <ul className="flex-1 divide-y divide-line overflow-y-auto">
            {sources.map((s) => {
              const related = flags.filter((f) => f.cited_sources.includes(s.id) && f.status !== "supported");
              const host = s.url.startsWith("http") ? new URL(s.url).hostname.replace(/^www\./, "") : s.url;
              return (
                <li key={s.id} id={`src-${s.id}`} className={cx("px-5 py-4", focus === s.id && "bg-raised")}>
                  <div className="flex items-start gap-3">
                    <span className="mt-px inline-flex h-[18px] items-center rounded border border-line-strong bg-card px-1 font-mono text-[11px] text-ink-2 shadow-[inset_0_-1px_0_rgba(23,23,23,0.08)]">
                      {s.id}
                    </span>
                    <div className="min-w-0">
                      <p className="text-[14px] font-medium">{s.title}</p>
                      {s.url.startsWith("http") ? (
                        <a
                          href={s.url}
                          target="_blank"
                          rel="noreferrer"
                          className="mt-1 inline-flex items-center gap-1 font-mono text-[12px] text-muted hover:text-ink"
                        >
                          {host}
                          <ExternalLink size={12} strokeWidth={1.5} />
                        </a>
                      ) : (
                        <p className="mt-1 font-mono text-[12px] text-muted">{host}</p>
                      )}
                      <blockquote className="mt-2 border-l-2 border-line-strong pl-3 text-[13px] leading-5 text-ink-2">
                        {s.snippet}
                      </blockquote>
                      {related.map((f, i) => (
                        <p key={i} className="mt-2 text-[12px] text-bad">
                          Cited for “{f.claim}” ({f.turn_id}), judged {f.status}
                        </p>
                      ))}
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </aside>
    </div>
  );
}
