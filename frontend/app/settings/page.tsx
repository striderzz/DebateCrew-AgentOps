"use client";

import { Check, X } from "lucide-react";
import { useEffect, useState } from "react";

import { PageTitle } from "@/components/Shell";
import { Button, Card, CardHeader, FieldLabel, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import type { PublicSettings, RoleModel } from "@/lib/types";

type Provider = "anthropic" | "openai" | "custom";
type TestResult = { ok: boolean; message: string; models?: string[] };

const ROLES: { key: string; label: string; hint: string }[] = [
  { key: "researcher", label: "Researcher", hint: "Needs Claude for the web search tool" },
  { key: "debater", label: "Proponent and Opponent", hint: "Called most often, so a cheap model fits" },
  { key: "judge", label: "Judge", hint: "The strongest model you can afford" },
  { key: "panel_judge", label: "Second judge", hint: "Another model family, for the panel" },
];

function KeyRow({
  provider,
  label,
  masked,
  value,
  onChange,
}: {
  provider: Provider;
  label: string;
  masked: string;
  value: string;
  onChange: (v: string) => void;
}) {
  const [test, setTest] = useState<TestResult | null>(null);
  const [testing, setTesting] = useState(false);
  async function run() {
    setTesting(true);
    setTest(null);
    try {
      setTest(await api<TestResult>("/api/settings/test", { method: "POST", body: JSON.stringify({ provider }) }));
    } catch (e) {
      setTest({ ok: false, message: (e as Error).message });
    }
    setTesting(false);
  }
  return (
    <div className="grid gap-3 border-b border-line px-5 py-4 last:border-b-0 md:grid-cols-[200px_minmax(0,1fr)_auto] md:items-center">
      <div>
        <p className="text-[14px]">{label}</p>
        <p className="font-mono text-[12px] text-muted">{masked || "not set"}</p>
      </div>
      <input
        type="password"
        autoComplete="off"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={masked ? "Leave blank to keep the saved key" : "Paste a key"}
        className={`${inputCls} h-9`}
        aria-label={`${label} key`}
      />
      <div className="flex items-center gap-3">
        <Button type="button" onClick={run} disabled={testing}>
          {testing ? "Testing" : "Test connection"}
        </Button>
      </div>
      {test && (
        <p className={`md:col-span-3 flex items-center gap-2 text-[13px] ${test.ok ? "text-good" : "text-bad"}`}>
          {test.ok ? <Check size={16} strokeWidth={1.5} /> : <X size={16} strokeWidth={1.5} />}
          <span className="text-ink-2">
            {test.message}
            {test.models?.length ? ` · ${test.models.length} models visible` : ""}
          </span>
        </p>
      )}
    </div>
  );
}

export default function SettingsPage() {
  const [s, setS] = useState<PublicSettings | null>(null);
  const [keys, setKeys] = useState({ anthropic_api_key: "", openai_api_key: "", custom_api_key: "" });
  const [baseUrl, setBaseUrl] = useState("");
  const [budget, setBudget] = useState("40");
  const [models, setModels] = useState<Record<string, RoleModel>>({});
  const [saved, setSaved] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<PublicSettings>("/api/settings")
      .then((v) => {
        setS(v);
        setBaseUrl(v.custom_base_url);
        setBudget(String(v.monthly_budget_usd));
        setModels(v.models);
      })
      .catch((e) => setError((e as Error).message));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const out = await api<PublicSettings>("/api/settings", {
        method: "PUT",
        body: JSON.stringify({ ...keys, custom_base_url: baseUrl, monthly_budget_usd: Number(budget), models }),
      });
      setS(out);
      setKeys({ anthropic_api_key: "", openai_api_key: "", custom_api_key: "" });
      setSaved("Saved to config.local.json");
      setTimeout(() => setSaved(""), 2400);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <PageTitle
        title="Settings"
        sub="Keys are stored in config.local.json on this machine, which git ignores. The API only ever returns the last four characters."
      />
      <form onSubmit={save} className="flex max-w-4xl flex-col gap-6">
        <Card>
          <CardHeader title="Provider keys" />
          <KeyRow provider="anthropic" label="Anthropic" masked={s?.anthropic_api_key ?? ""} value={keys.anthropic_api_key}
            onChange={(v) => setKeys((k) => ({ ...k, anthropic_api_key: v }))} />
          <KeyRow provider="openai" label="OpenAI" masked={s?.openai_api_key ?? ""} value={keys.openai_api_key}
            onChange={(v) => setKeys((k) => ({ ...k, openai_api_key: v }))} />
          <KeyRow provider="custom" label="Custom endpoint" masked={s?.custom_api_key ?? ""} value={keys.custom_api_key}
            onChange={(v) => setKeys((k) => ({ ...k, custom_api_key: v }))} />
          <div className="border-t border-line px-5 py-4">
            <FieldLabel htmlFor="base" hint="Any OpenAI-compatible server">
              Custom base URL
            </FieldLabel>
            <input id="base" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="http://localhost:11434/v1"
              className={`${inputCls} h-9 font-mono text-[13px]`} />
          </div>
        </Card>

        <Card>
          <CardHeader title="Models by role" />
          {ROLES.map((r) => {
            const m = models[r.key];
            if (!m) return null;
            return (
              <div key={r.key} className="grid gap-3 border-b border-line px-5 py-4 last:border-b-0 md:grid-cols-[200px_160px_minmax(0,1fr)] md:items-center">
                <div>
                  <p className="text-[14px]">{r.label}</p>
                  <p className="text-[12px] text-muted">{r.hint}</p>
                </div>
                <select
                  aria-label={`${r.label} provider`}
                  value={m.provider}
                  onChange={(e) => setModels((all) => ({ ...all, [r.key]: { ...m, provider: e.target.value as RoleModel["provider"] } }))}
                  className={`${inputCls} h-9`}
                >
                  <option value="anthropic">Anthropic</option>
                  <option value="openai">OpenAI</option>
                  <option value="custom">Custom</option>
                  <option value="fake">Fake (offline)</option>
                </select>
                <input
                  aria-label={`${r.label} model`}
                  value={m.model}
                  onChange={(e) => setModels((all) => ({ ...all, [r.key]: { ...m, model: e.target.value } }))}
                  className={`${inputCls} h-9 font-mono text-[13px]`}
                />
              </div>
            );
          })}
        </Card>

        <Card>
          <CardHeader title="Budget" />
          <div className="flex flex-wrap items-end gap-4 px-5 py-4">
            <div>
              <FieldLabel htmlFor="budget">Monthly cap in USD</FieldLabel>
              <input id="budget" type="number" min={0} step={1} value={budget} onChange={(e) => setBudget(e.target.value)}
                className={`${inputCls} tabular h-9 w-40 font-mono`} />
            </div>
            <p className="max-w-md pb-2 text-[13px] text-muted">Every model call is checked against this cap first. A debate stops with a clear message when the month is used up.</p>
          </div>
        </Card>

        <div className="flex items-center gap-4">
          <Button type="submit" variant="primary">
            Save settings
          </Button>
          {saved && <span className="text-[13px] text-good">{saved}</span>}
          {error && <span className="text-[13px] text-bad">{error}</span>}
        </div>
      </form>
    </>
  );
}
