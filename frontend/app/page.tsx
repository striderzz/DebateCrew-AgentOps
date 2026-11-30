"use client";

import { ArrowRight, FileText, Upload, X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { PageTitle } from "@/components/Shell";
import { Button, Card, CardHeader, FieldLabel, Segmented, Toggle, inputCls } from "@/components/ui";
import { api, usd } from "@/lib/api";
import type { DebateConfig, Estimate, PublicSettings } from "@/lib/types";

const EXAMPLES = [
  "A 5-person startup building B2B SaaS should use Postgres rather than MongoDB",
  "Remote work raises productivity for software teams",
  "A seed-stage startup should build its backend as a monolith rather than microservices",
];

interface UploadedDoc {
  id: string;
  filename: string;
  chars: number;
}

const AGENTS: { role: string; key: string; job: string }[] = [
  { role: "Researcher", key: "researcher", job: "Builds a numbered evidence pack from the web or your files" },
  { role: "Proponent", key: "debater", job: "Argues for the motion, citing sources" },
  { role: "Opponent", key: "debater", job: "Argues against the motion, citing sources" },
  { role: "Judge", key: "judge", job: "Fact-checks claims, scores both sides, writes the memo fields" },
];

export default function NewDebate() {
  const router = useRouter();
  const [cfg, setCfg] = useState<DebateConfig>({
    motion: "",
    context: "",
    rounds: 3,
    research: "web",
    position_swap: true,
    judge_panel: false,
    upload_ids: [],
  });
  const [docs, setDocs] = useState<UploadedDoc[]>([]);
  const [settings, setSettings] = useState<PublicSettings | null>(null);
  const [estimate, setEstimate] = useState<Estimate | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const set = <K extends keyof DebateConfig>(k: K, v: DebateConfig[K]) => setCfg((c) => ({ ...c, [k]: v }));

  useEffect(() => {
    api<PublicSettings>("/api/settings").then(setSettings).catch(() => setError("Cannot reach the API on port 8000"));
  }, []);

  useEffect(() => {
    const t = setTimeout(() => {
      api<Estimate>("/api/estimate", {
        method: "POST",
        body: JSON.stringify({ ...cfg, motion: cfg.motion.length >= 8 ? cfg.motion : "placeholder motion" }),
      })
        .then(setEstimate)
        .catch(() => setEstimate(null));
    }, 250);
    return () => clearTimeout(t);
  }, [cfg]);

  async function onFiles(files: FileList | null) {
    if (!files) return;
    setError("");
    for (const f of Array.from(files)) {
      const fd = new FormData();
      fd.append("file", f);
      try {
        const doc = await api<UploadedDoc>("/api/uploads", { method: "POST", body: fd });
        setDocs((d) => [...d, doc]);
      } catch (e) {
        setError(`${f.name}: ${(e as Error).message}`);
      }
    }
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = { ...cfg, upload_ids: cfg.research === "uploads" ? docs.map((d) => d.id) : [] };
      const { id } = await api<{ id: string }>("/api/debates", { method: "POST", body: JSON.stringify(body) });
      router.push(`/debates/${id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  const canSubmit = cfg.motion.trim().length >= 8 && !(cfg.research === "uploads" && docs.length === 0);
  const needsClaude = settings ? Object.values(settings.models).some((m) => m.provider === "anthropic") : false;
  const missingKey = settings !== null && needsClaude && !settings.anthropic_api_key;

  return (
    <>
      <PageTitle
        title="Stress-test a decision"
        sub="Two agents argue your motion over several rounds, citing evidence. A judge fact-checks them, scores both sides and writes a decision memo."
      />

      {missingKey && (
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-line-strong bg-card px-5 py-4">
          <div>
            <p className="text-[14px] font-medium">Add your Anthropic key to run real debates</p>
            <p className="mt-1 text-[13px] text-ink-2">The crew runs on Claude. Paste a key in Settings; it is checked, saved locally and used right away.</p>
          </div>
          <Link
            href="/settings"
            className="inline-flex h-9 items-center rounded-lg bg-ink px-4 text-[14px] font-medium text-white transition-colors duration-150 hover:bg-[#2a2a2a]"
          >
            Open Settings
          </Link>
        </div>
      )}

      <form onSubmit={submit} className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Card>
          <div className="flex flex-col gap-6 p-6">
            <div>
              <FieldLabel htmlFor="motion" hint={`${cfg.motion.length} / 500`}>
                Motion
              </FieldLabel>
              <textarea
                id="motion"
                rows={3}
                maxLength={500}
                value={cfg.motion}
                onChange={(e) => set("motion", e.target.value)}
                placeholder="A decision or a claim, phrased so one side can argue for it"
                className={`${inputCls} resize-none py-3 text-[16px] leading-6`}
              />
              <div className="mt-3 flex flex-wrap gap-2">
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    onClick={() => set("motion", ex)}
                    className="max-w-full truncate rounded-md border border-line px-2 py-1 text-left text-[12px] text-ink-2 transition-colors duration-150 hover:border-line-strong hover:text-ink"
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <FieldLabel htmlFor="context" hint="Optional">
                Context
              </FieldLabel>
              <textarea
                id="context"
                rows={2}
                value={cfg.context}
                onChange={(e) => set("context", e.target.value)}
                placeholder="Constraints the debaters should know, like team size, budget or deadline"
                className={`${inputCls} resize-none py-2`}
              />
            </div>

            <div className="grid gap-6 sm:grid-cols-2">
              <div>
                <FieldLabel>Rounds</FieldLabel>
                <Segmented
                  label="Rounds"
                  value={cfg.rounds}
                  onChange={(v) => set("rounds", v)}
                  options={[2, 3, 4, 5].map((n) => ({ value: n, label: String(n) }))}
                />
                <p className="mt-2 text-[12px] text-muted">Opening, rebuttals, closing</p>
              </div>
              <div>
                <FieldLabel>Evidence</FieldLabel>
                <Segmented
                  label="Evidence"
                  value={cfg.research}
                  onChange={(v) => set("research", v)}
                  options={[
                    { value: "web", label: "Web search" },
                    { value: "uploads", label: "My files" },
                    { value: "none", label: "None" },
                  ]}
                />
              </div>
            </div>

            {cfg.research === "uploads" && (
              <div className="rounded-xl border border-dashed border-line-strong p-4">
                <input
                  ref={fileRef}
                  type="file"
                  accept=".txt,.md,.pdf"
                  multiple
                  hidden
                  onChange={(e) => onFiles(e.target.files)}
                />
                <div className="flex items-center justify-between gap-4">
                  <p className="text-[13px] text-ink-2">PDF, Markdown or text, up to 5 MB each</p>
                  <Button type="button" onClick={() => fileRef.current?.click()}>
                    <Upload size={16} strokeWidth={1.5} />
                    Add files
                  </Button>
                </div>
                {docs.length > 0 && (
                  <ul className="mt-4 flex flex-col gap-1">
                    {docs.map((d) => (
                      <li key={d.id} className="flex h-8 items-center gap-2 rounded-md bg-raised px-2 text-[13px]">
                        <FileText size={16} strokeWidth={1.5} className="text-muted" />
                        <span className="truncate">{d.filename}</span>
                        <span className="tabular ml-auto font-mono text-[12px] text-muted">
                          {d.chars.toLocaleString()} chars
                        </span>
                        <button
                          type="button"
                          aria-label={`Remove ${d.filename}`}
                          onClick={() => setDocs((all) => all.filter((x) => x.id !== d.id))}
                          className="rounded p-1 text-muted hover:text-ink"
                        >
                          <X size={14} strokeWidth={1.5} />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )}

            <div className="divide-y divide-line border-y border-line">
              <Toggle
                checked={cfg.position_swap}
                onChange={(v) => set("position_swap", v)}
                label="Position-swap check"
                hint="The judge scores the debate again with the sides anonymized and their order flipped. A verdict that changes is flagged."
              />
              <Toggle
                checked={cfg.judge_panel}
                onChange={(v) => set("judge_panel", v)}
                label="Second judge from another model family"
                hint={`Adds ${settings?.models.panel_judge.model ?? "the panel model"} as an independent judge and reports agreement.`}
              />
            </div>

            {error && <p className="text-[13px] text-bad">{error}</p>}

            <div className="flex items-center justify-between gap-4">
              <p className="tabular text-[13px] text-ink-2">
                Estimated cost <span className="font-mono text-ink">{usd(estimate?.total_usd, 2)}</span>
                <span className="text-muted">
                  {estimate ? (estimate.from_history ? " from your past runs" : " before any runs") : ""}
                </span>
              </p>
              <Button type="submit" variant="primary" disabled={!canSubmit || busy} className="h-11 px-5">
                {busy ? "Starting" : "Start debate"}
                <ArrowRight size={16} strokeWidth={1.5} />
              </Button>
            </div>
          </div>
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title="The crew" meta="4 agents" />
            <ol className="flex flex-col">
              {AGENTS.map((a, i) => {
                const m = settings?.models[a.key];
                return (
                  <li key={a.role} className="flex gap-3 border-b border-line px-5 py-4 last:border-b-0">
                    <span className="tabular w-4 pt-px font-mono text-[12px] text-muted">{i + 1}</span>
                    <div className="min-w-0">
                      <p className="flex items-center gap-2 text-[14px] font-medium">
                        {a.role === "Proponent" && <span className="h-2 w-2 rounded-full bg-pro" aria-hidden />}
                        {a.role === "Opponent" && <span className="h-2 w-2 rounded-full bg-con" aria-hidden />}
                        {a.role}
                      </p>
                      <p className="mt-1 text-[13px] text-ink-2">{a.job}</p>
                      <p className="mt-1 truncate font-mono text-[12px] text-muted">{m ? m.model : "—"}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </Card>

          {estimate && (
            <Card>
              <CardHeader title="Cost estimate" meta={estimate.from_history ? "from history" : "assumed tokens"} />
              <table className="tabular w-full text-[13px]">
                <tbody>
                  {estimate.lines.map((l) => (
                    <tr key={l.role} className="border-b border-line last:border-b-0">
                      <td className="px-5 py-2 capitalize text-ink-2">{l.role}</td>
                      <td className="py-2 text-right font-mono text-muted">×{l.calls}</td>
                      <td className="px-5 py-2 text-right font-mono">{usd(l.cost_usd)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      </form>
    </>
  );
}
