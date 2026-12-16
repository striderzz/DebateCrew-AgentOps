"use client";

import { ArrowLeft, BookOpen, Download, Play } from "lucide-react";
import Link from "next/link";
import { useParams, useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";

import { CostPanel, EvidenceDrawer, FactChecks, PendingTurn, Scorecard, Timeline, TurnCard, type Step } from "@/components/debate";
import { Button, cx, Empty, SideDot } from "@/components/ui";
import { api, API_URL, memoUrl, SHOWCASE, usd } from "@/lib/api";
import type { BiasReport, CostSummary, DebateState, Side, Source, Turn, Verdict } from "@/lib/types";

interface Live {
  config: DebateState["config"];
  sources: Source[] | null;
  turns: Turn[];
  pending: { round: number; side: Side } | null;
  verdict: Verdict | null;
  bias: BiasReport | null;
  cost: CostSummary | null;
  status: DebateState["status"];
  error: string;
  warnings: string[];
  step: string;
}

const EMPTY: Live = {
  config: null,
  sources: null,
  turns: [],
  pending: null,
  verdict: null,
  bias: null,
  cost: null,
  status: "queued",
  error: "",
  warnings: [],
  step: "",
};

type Ev = { type: string; data: Record<string, unknown> };

function reduce(s: Live, ev: Ev): Live {
  const d = ev.data;
  switch (ev.type) {
    case "created":
      // First event in every stream: start from a clean slate (also resets a replay).
      return { ...EMPTY, config: s.config };
    case "status":
      return { ...s, status: "running", step: String(d.step) };
    case "sources":
      return { ...s, status: "running", sources: d.sources as Source[] };
    case "turn_started":
      return { ...s, status: "running", pending: { round: d.round as number, side: d.side as Side } };
    case "turn": {
      const t = d.turn as Turn;
      return { ...s, turns: [...s.turns.filter((x) => x.id !== t.id), t], pending: null };
    }
    case "verdict":
      return { ...s, verdict: d.verdict as Verdict, step: "bias" };
    case "bias":
      return { ...s, bias: d.bias as BiasReport };
    case "cost":
      return { ...s, cost: d as unknown as CostSummary };
    case "warning":
      return { ...s, warnings: [...s.warnings, String(d.message)] };
    case "done":
      return { ...s, status: "done", pending: null };
    case "failed":
      return { ...s, status: "error", error: String(d.message), pending: null };
    default:
      return s;
  }
}

const EVENT_TYPES = ["created", "status", "sources", "turn_started", "turn", "verdict", "bias", "cost", "warning", "done", "failed"];

function useDebate(id: string, replay: boolean, replayKey: number) {
  const [live, setLive] = useState<Live>(EMPTY);
  const queue = useRef<Ev[]>([]);

  useEffect(() => {
    let closed = false;
    let es: EventSource | undefined;
    queue.current = [];
    const feed = (ev: Ev) => {
      if (replay) queue.current.push(ev);
      else setLive((s) => reduce(s, ev));
    };
    const fail = (e: unknown) => !closed && setLive((s) => ({ ...s, status: "error", error: (e as Error).message }));

    if (SHOWCASE) {
      // A recorded run carries its whole event log, so no stream is needed.
      api<{ state: DebateState; events: Ev[] }>(`/api/debates/${id}`)
        .then(({ state, events }) => {
          if (closed) return;
          setLive((s) => ({ ...s, config: state.config }));
          events.forEach(feed);
        })
        .catch(fail);
    } else {
      api<{ state: DebateState }>(`/api/debates/${id}`)
        .then(({ state }) => !closed && setLive((s) => ({ ...s, config: state.config })))
        .catch(fail);
      const source = new EventSource(`${API_URL}/api/debates/${id}/events`);
      es = source;
      EVENT_TYPES.forEach((type) =>
        source.addEventListener(type, (e: MessageEvent) => {
          feed({ type, data: JSON.parse(e.data || "{}") });
          if (type === "done" || type === "failed") source.close();
        }),
      );
    }

    // In replay mode, reveal one event at a time so the debate plays back at reading pace.
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = () => {
      const ev = queue.current.shift();
      if (ev) setLive((s) => reduce(s, ev));
      const delay = !ev ? 200 : ev.type === "turn" ? 1400 : ev.type === "turn_started" ? 500 : 120;
      if (!closed) timer = setTimeout(tick, delay);
    };
    if (replay) tick();

    return () => {
      closed = true;
      es?.close();
      if (timer) clearTimeout(timer);
    };
  }, [id, replay, replayKey]);

  return live;
}

function DebateView() {
  const { id } = useParams<{ id: string }>();
  const search = useSearchParams();
  const [replayKey, setReplayKey] = useState(0);
  const replay = search.get("replay") === "1" || replayKey > 0;
  const live = useDebate(id, replay, replayKey);
  const [drawer, setDrawer] = useState<{ open: boolean; focus: string | null }>({ open: false, focus: null });

  const openSource = useCallback((sid: string) => setDrawer({ open: true, focus: sid }), []);
  const closeDrawer = useCallback(() => setDrawer((d) => ({ ...d, open: false })), []);

  const cfg = live.config;
  const rounds = cfg?.rounds ?? 3;
  const sourceIds = useMemo(() => new Set((live.sources ?? []).map((s) => s.id)), [live.sources]);
  const flags = live.verdict?.claim_flags ?? [];

  const steps: Step[] = useMemo(() => {
    const has = (r: number, side: Side) => live.turns.some((t) => t.round === r && t.side === side);
    const list: Step[] = [
      {
        key: "evidence",
        label: "Evidence",
        sub: live.sources ? `${live.sources.length} sources` : cfg?.research === "none" ? "none" : "searching",
        state: live.sources ? "done" : "pending",
      },
    ];
    for (let r = 1; r <= rounds; r++) {
      const done = has(r, "pro") && has(r, "con");
      const name = r === 1 ? "Opening" : r === rounds ? "Closing" : "Rebuttal";
      list.push({ key: `r${r}`, label: `Round ${r}`, sub: name.toLowerCase(), state: done ? "done" : "pending" });
    }
    list.push({ key: "judge", label: "Judge", sub: live.verdict ? "scored" : "fact-check, score", state: live.verdict ? "done" : "pending" });
    list.push({
      key: "bias",
      label: "Bias check",
      sub: live.bias ? (live.bias.swap_consistent === false ? "inconsistent" : "checked") : "swap",
      state: !cfg?.position_swap && !cfg?.judge_panel ? "skipped" : live.bias ? "done" : "pending",
    });
    if (live.status === "running" || live.status === "queued") {
      const next = list.find((s) => s.state === "pending");
      if (next) next.state = "active";
    }
    return list;
  }, [live, cfg, rounds]);

  const byRound = Array.from({ length: rounds }, (_, i) => i + 1);
  const turn = (r: number, side: Side) => live.turns.find((t) => t.round === r && t.side === side);
  const flagsFor = (tid: string) => flags.filter((f) => f.turn_id === tid);
  const running = live.status === "running" || live.status === "queued";

  return (
    <>
      <Link href={SHOWCASE ? "/" : "/history"} className="mb-4 inline-flex items-center gap-2 text-[13px] text-ink-2 hover:text-ink">
        <ArrowLeft size={16} strokeWidth={1.5} />
        {SHOWCASE ? "All debates" : "History"}
      </Link>

      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 max-w-3xl">
          <h1 className="text-[24px] leading-[1.25] font-normal md:text-[28px]">{cfg?.motion ?? "Loading"}</h1>
          <p className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-ink-2">
            <span className="flex items-center gap-2">
              <span
                className={cx(
                  "h-2 w-2 rounded-full",
                  running ? "animate-pulse bg-ink" : live.status === "done" ? "bg-good" : "bg-bad",
                )}
              />
              {running ? (replay ? "Replaying" : "Live") : live.status === "done" ? "Finished" : "Failed"}
            </span>
            <span>{rounds} rounds</span>
            <span>{cfg?.research === "web" ? "Web evidence" : cfg?.research === "uploads" ? "Your files" : "No evidence pack"}</span>
            <span className="tabular font-mono">{usd(live.cost?.total_usd)}</span>
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setDrawer({ open: true, focus: null })}>
            <BookOpen size={16} strokeWidth={1.5} />
            Evidence
            <span className="tabular font-mono text-[12px] text-muted">{live.sources?.length ?? 0}</span>
          </Button>
          {live.status === "done" && (
            <Button onClick={() => setReplayKey((k) => k + 1)}>
              <Play size={16} strokeWidth={1.5} />
              Replay
            </Button>
          )}
          <a
            href={live.status === "done" ? memoUrl(id) : undefined}
            download={SHOWCASE ? `debate-${id}-memo.md` : undefined}
            aria-disabled={live.status !== "done"}
            className={cx(
              "inline-flex h-9 items-center gap-2 rounded-lg bg-ink px-4 text-[14px] font-medium text-white transition-colors duration-150 hover:bg-[#2a2a2a]",
              live.status !== "done" && "pointer-events-none opacity-50",
            )}
          >
            <Download size={16} strokeWidth={1.5} />
            Export memo
          </a>
        </div>
      </div>

      {live.error && (
        <div role="alert" className="mb-6 rounded-xl border border-bad/30 bg-card px-5 py-4 text-[14px]">
          <p className="font-medium text-bad">The debate stopped</p>
          <p className="mt-1 text-ink-2">{live.error}</p>
          {/key|api_key|authentication/i.test(live.error) && (
            <Link href="/settings" className="mt-2 inline-block text-ink underline underline-offset-4">
              Add or fix the key in Settings
            </Link>
          )}
        </div>
      )}
      {live.warnings.map((w) => (
        <p key={w} className="mb-4 text-[13px] text-warn">
          {w}
        </p>
      ))}

      <Timeline steps={steps} />

      <div className="mt-8 grid grid-cols-1 gap-x-6 md:grid-cols-2">
        <div className="mb-4 hidden items-center gap-2 text-[13px] md:flex">
          <SideDot side="pro" />
          <span className="font-medium">Proponent</span>
          <span className="text-muted">argues for</span>
        </div>
        <div className="mb-4 hidden items-center gap-2 text-[13px] md:flex">
          <SideDot side="con" />
          <span className="font-medium">Opponent</span>
          <span className="text-muted">argues against</span>
        </div>
        {byRound.map((r) => {
          const pro = turn(r, "pro");
          const con = turn(r, "con");
          const pendPro = live.pending?.round === r && live.pending.side === "pro";
          const pendCon = live.pending?.round === r && live.pending.side === "con";
          if (!pro && !con && !pendPro && !pendCon) return null;
          return (
            <div key={r} className="contents">
              <p className="col-span-full mt-2 mb-2 font-mono text-[12px] text-muted">
                Round {r} · {r === 1 ? "opening" : r === rounds ? "closing" : "rebuttal"}
              </p>
              <div className="mb-4">
                {pro ? <TurnCard turn={pro} onOpen={openSource} sourceIds={sourceIds} flags={flagsFor(pro.id)} /> : pendPro ? <PendingTurn side="pro" /> : null}
              </div>
              <div className="mb-4">
                {con ? <TurnCard turn={con} onOpen={openSource} sourceIds={sourceIds} flags={flagsFor(con.id)} /> : pendCon ? <PendingTurn side="con" /> : null}
              </div>
            </div>
          );
        })}
      </div>

      {live.turns.length === 0 && !live.pending && running && (
        <Empty title={live.step === "research" || cfg?.research === "web" ? "Gathering evidence" : "Starting"}>
          The Researcher is building the evidence pack. Turns appear here as each debater finishes.
        </Empty>
      )}

      {live.verdict && (
        <div className="mt-8 flex flex-col gap-6">
          <Scorecard v={live.verdict} bias={live.bias} swapOn={!!cfg?.position_swap} panelOn={!!cfg?.judge_panel} onOpen={openSource} sourceIds={sourceIds} />
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_420px]">
            <FactChecks flags={flags} onOpen={openSource} sourceIds={sourceIds} />
            <CostPanel cost={live.cost} />
          </div>
        </div>
      )}

      {!live.verdict && live.cost && live.cost.calls > 0 && (
        <div className="mt-8 max-w-[420px]">
          <CostPanel cost={live.cost} />
        </div>
      )}

      <EvidenceDrawer open={drawer.open} onClose={closeDrawer} sources={live.sources ?? []} focus={drawer.focus} flags={flags} />
    </>
  );
}

export default function Page() {
  return (
    <Suspense>
      <DebateView />
    </Suspense>
  );
}
