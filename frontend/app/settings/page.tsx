"use client";

import { Check, KeyRound, X } from "lucide-react";
import { useEffect, useState } from "react";

import { PageTitle } from "@/components/Shell";
import { Button, Card, CardHeader, cx, FieldLabel, inputCls } from "@/components/ui";
import { api } from "@/lib/api";
import type { PublicSettings, RoleModel } from "@/lib/types";

type Provider = "anthropic" | "openai" | "custom";
type KeyResult = { ok: boolean; message: string; models?: string[]; saved?: boolean; settings?: PublicSettings };

const PROVIDERS: { id: Provider; label: string; hint: string; placeholder: string }[] = [
  { id: "anthropic", label: "Anthropic", hint: "Used by every agent by default", placeholder: "sk-ant-…" },
  { id: "openai", label: "OpenAI", hint: "Optional, for the second judge", placeholder: "sk-…" },
  { id: "custom", label: "Custom endpoint", hint: "Any OpenAI-compatible server", placeholder: "Key, if the server needs one" },
];

const ROLES: { key: string; label: string; hint: string }[] = [
  { key: "researcher", label: "Researcher", hint: "Needs Claude for the web search tool" },
  { key: "debater", label: "Proponent and Opponent", hint: "Called most often, so a cheap model fits" },
  { key: "judge", label: "Judge", hint: "The strongest model you can afford" },
  { key: "panel_judge", label: "Second judge", hint: "Another model family, for the panel" },
];

const SOURCE_LABEL = { settings: "saved here", env: "from environment or .env", "": "not set" } as const;

function KeyRow({
  provider,
  settings,
  onSettings,
}: {
  provider: (typeof PROVIDERS)[number];
  settings: PublicSettings;
  onSettings: (s: PublicSettings) => void;
}) {
  const [key, setKey] = useState("");
  const [base, setBase] = useState(settings.custom_base_url);
  const [busy, setBusy] = useState<"" | "save" | "test" | "remove">("");
  const [result, setResult] = useState<KeyResult | null>(null);

  const masked = settings[`${provider.id}_api_key` as const];
  const source = settings.key_sources?.[provider.id] ?? "";
  const isCustom = provider.id === "custom";
  const canSave = isCustom ? Boolean(key || base) : Boolean(key);

  async function saveAndTest() {
    setBusy("save");
    setResult(null);
    try {
      const r = await api<KeyResult>(`/api/settings/keys/${provider.id}`, {
        method: "POST",
        body: JSON.stringify({ provider: provider.id, api_key: key, base_url: isCustom ? base : undefined }),
      });
      setResult(r);
      if (r.saved && r.settings) {
        onSettings(r.settings);
        setKey("");
      }
    } catch (e) {
      setResult({ ok: false, message: (e as Error).message });
    }
    setBusy("");
  }

  async function testSaved() {
    setBusy("test");
    setResult(null);
    try {
      setResult(await api<KeyResult>("/api/settings/test", { method: "POST", body: JSON.stringify({ provider: provider.id }) }));
    } catch (e) {
      setResult({ ok: false, message: (e as Error).message });
    }
    setBusy("");
  }

  async function remove() {
    setBusy("remove");
    try {
      onSettings(await api<PublicSettings>(`/api/settings/keys/${provider.id}`, { method: "DELETE" }));
      setResult(null);
    } catch (e) {
      setResult({ ok: false, message: (e as Error).message });
    }
    setBusy("");
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (canSave) saveAndTest();
      }}
      className="border-b border-line px-5 py-5 last:border-b-0"
    >
      <div className="grid gap-4 md:grid-cols-[200px_minmax(0,1fr)]">
        <div>
          <p className="text-[14px]">{provider.label}</p>
          <p className="mt-1 text-[12px] text-muted">{provider.hint}</p>
        </div>
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-2 text-[13px]">
            <KeyRound size={16} strokeWidth={1.5} className="text-muted" />
            <span className="font-mono text-ink">{masked || "—"}</span>
            <span className={cx("text-[12px]", source ? "text-ink-2" : "text-muted")}>{SOURCE_LABEL[source]}</span>
            {source === "settings" && (
              <button
                type="button"
                onClick={remove}
                disabled={busy !== ""}
                className="ml-auto rounded-md px-2 py-1 text-[12px] text-ink-2 transition-colors duration-150 hover:bg-raised hover:text-bad"
              >
                {busy === "remove" ? "Removing" : "Remove"}
              </button>
            )}
          </div>

          {isCustom && (
            <input
              value={base}
              onChange={(e) => setBase(e.target.value)}
              placeholder="http://localhost:11434/v1"
              aria-label="Custom base URL"
              className={`${inputCls} h-9 font-mono text-[13px]`}
            />
          )}

          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              type="password"
              autoComplete="off"
              spellCheck={false}
              value={key}
              onChange={(e) => setKey(e.target.value)}
              placeholder={masked ? "Paste a new key to replace it" : provider.placeholder}
              aria-label={`${provider.label} key`}
              className={`${inputCls} h-9 min-w-0 flex-1 font-mono text-[13px]`}
            />
            <Button type="submit" variant="primary" disabled={!canSave || busy !== ""}>
              {busy === "save" ? "Checking" : "Save and test"}
            </Button>
            {masked && (
              <Button type="button" onClick={testSaved} disabled={busy !== ""}>
                {busy === "test" ? "Testing" : "Test"}
              </Button>
            )}
          </div>

          {result && (
            <p className={cx("flex items-start gap-2 text-[13px]", result.ok ? "text-good" : "text-bad")}>
              {result.ok ? <Check size={16} strokeWidth={1.5} className="mt-0.5 shrink-0" /> : <X size={16} strokeWidth={1.5} className="mt-0.5 shrink-0" />}
              <span className="text-ink-2">
                {result.ok
                  ? `${result.saved ? "Saved. " : ""}Connected${result.models?.length ? `, ${result.models.length} models visible` : ""}. ${
                      result.saved ? "The next debate uses it, no restart needed." : ""
                    }`
                  : `${result.saved === false ? "Not saved. " : ""}${result.message}`}
              </span>
            </p>
          )}
        </div>
      </div>
    </form>
  );
}

export default function SettingsPage() {
  const [s, setS] = useState<PublicSettings | null>(null);
  const [budget, setBudget] = useState("40");
  const [models, setModels] = useState<Record<string, RoleModel>>({});
  const [saved, setSaved] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api<PublicSettings>("/api/settings")
      .then((v) => {
        setS(v);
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
        body: JSON.stringify({ monthly_budget_usd: Number(budget), models }),
      });
      setS(out);
      setSaved("Saved");
      setTimeout(() => setSaved(""), 2400);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <>
      <PageTitle
        title="Settings"
        sub="Keys are checked before they are saved, stored in config.local.json on this machine (git ignores it) and used from the next debate on. The API only ever returns the last four characters."
      />

      <div className="flex max-w-4xl flex-col gap-6">
        <Card>
          <CardHeader title="Provider keys" />
          {s ? (
            PROVIDERS.map((p) => <KeyRow key={p.id} provider={p} settings={s} onSettings={setS} />)
          ) : (
            <p className="px-5 py-6 text-[13px] text-muted">{error || "Loading"}</p>
          )}
        </Card>

        <form onSubmit={save} className="flex flex-col gap-6">
          <Card>
            <CardHeader title="Models by role" />
            {ROLES.map((r) => {
              const m = models[r.key];
              if (!m) return null;
              return (
                <div
                  key={r.key}
                  className="grid gap-3 border-b border-line px-5 py-4 last:border-b-0 md:grid-cols-[200px_160px_minmax(0,1fr)] md:items-center"
                >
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
                <input
                  id="budget"
                  type="number"
                  min={0}
                  step={1}
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                  className={`${inputCls} tabular h-9 w-40 font-mono`}
                />
              </div>
              <p className="max-w-md pb-2 text-[13px] text-muted">
                Every model call is checked against this cap first. A debate stops with a clear message when the month is used up.
              </p>
            </div>
          </Card>

          <div className="flex items-center gap-4">
            <Button type="submit" variant="primary">
              Save models and budget
            </Button>
            {saved && <span className="text-[13px] text-good">{saved}</span>}
            {error && s && <span className="text-[13px] text-bad">{error}</span>}
          </div>
        </form>
      </div>
    </>
  );
}
