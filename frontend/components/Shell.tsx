"use client";

import { CodeXml, FlaskConical, History, MessagesSquare, Plus, Settings2 } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { api, REPO_URL, SHOWCASE, usd } from "@/lib/api";
import { cx } from "./ui";

const NAV = SHOWCASE
  ? [
      { href: "/", label: "Debates", icon: MessagesSquare },
      { href: "/evals", label: "Evals", icon: FlaskConical },
      { href: REPO_URL, label: "Source code", icon: CodeXml },
    ]
  : [
      { href: "/", label: "New debate", icon: Plus },
      { href: "/history", label: "History", icon: History },
      { href: "/evals", label: "Evals", icon: FlaskConical },
      { href: "/settings", label: "Settings", icon: Settings2 },
    ];

function BudgetMeter() {
  const [data, setData] = useState<{ month_spend_usd: number; monthly_budget_usd: number } | null>(null);
  const pathname = usePathname();
  useEffect(() => {
    if (SHOWCASE) return;
    api<{ month_spend_usd: number; monthly_budget_usd: number }>("/api/costs").then(setData).catch(() => setData(null));
  }, [pathname]);
  if (!data) return null;
  const share = data.monthly_budget_usd > 0 ? Math.min(1, data.month_spend_usd / data.monthly_budget_usd) : 0;
  return (
    <div className="px-3">
      <div className="flex items-baseline justify-between text-[12px]">
        <span className="text-ink-2">Spend this month</span>
        <span className="tabular font-mono text-ink">
          {usd(data.month_spend_usd, 2)} <span className="text-muted">/ {usd(data.monthly_budget_usd, 2)}</span>
        </span>
      </div>
      <div className="mt-2 h-1 overflow-hidden rounded-full bg-line-strong">
        <div className={cx("h-full rounded-full", share > 0.9 ? "bg-bad" : "bg-ink")} style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  );
}

function Mark() {
  // Two opposed bars meeting a center rule: the debate, in one glyph.
  return (
    <svg width="18" height="18" viewBox="0 0 18 18" aria-hidden>
      <rect x="1" y="5" width="7" height="3" rx="1.5" fill="var(--color-pro)" />
      <rect x="10" y="10" width="7" height="3" rx="1.5" fill="var(--color-con)" />
      <rect x="8.25" y="2" width="1.5" height="14" rx="0.75" fill="var(--color-ink)" />
    </svg>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const active = (href: string) => {
    const debates = pathname.startsWith("/debates");
    if (href === "/") return pathname === "/" || (SHOWCASE && debates);
    return pathname.startsWith(href) || (href === "/history" && debates);
  };

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-60 shrink-0 flex-col border-r border-line bg-sunk md:flex">
        <Link href="/" className="flex h-16 items-center gap-2 px-6">
          <Mark />
          <span className="text-[16px] font-medium tracking-normal">DebateCrew</span>
        </Link>
        <nav className="flex flex-col gap-1 px-3 pt-2">
          {NAV.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              className={cx(
                "flex h-9 items-center gap-3 rounded-lg px-3 text-[14px] transition-colors duration-150",
                active(href)
                  ? "bg-card font-medium text-ink shadow-[0_1px_2px_rgba(0,0,0,0.05)] ring-1 ring-line"
                  : "text-ink-2 hover:bg-raised hover:text-ink",
              )}
            >
              <Icon size={16} strokeWidth={1.5} className={active(href) ? "text-ink" : "text-muted"} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="mt-auto border-t border-line py-4">
          {SHOWCASE ? <p className="px-6 text-[12px] text-muted">Recorded runs, read-only</p> : <BudgetMeter />}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 items-center gap-2 border-b border-line px-4 md:hidden">
          <Mark />
          <span className="font-medium">DebateCrew</span>
          <nav className="ml-auto flex gap-1">
            {NAV.map(({ href, label, icon: Icon }) => (
              <Link key={href} href={href} aria-label={label} className="rounded-lg p-2 text-ink-2 hover:bg-raised">
                <Icon size={18} strokeWidth={1.5} />
              </Link>
            ))}
          </nav>
        </header>
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-6 md:px-8 md:py-8">{children}</main>
      </div>
    </div>
  );
}

export function PageTitle({ title, sub, action }: { title: string; sub?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-[28px] leading-[1.15] font-normal">{title}</h1>
        {sub && <p className="mt-2 max-w-2xl text-[14px] text-ink-2">{sub}</p>}
      </div>
      {action}
    </div>
  );
}
