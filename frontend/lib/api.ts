export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** The public deployment has no backend: it reads recorded debates from public/showcase. */
export const SHOWCASE = process.env.NEXT_PUBLIC_SHOWCASE === "1";
export const REPO_URL = "https://github.com/striderzz/DebateCrew-AgentOps";

function recordedFile(path: string): string | null {
  if (path === "/api/debates") return "/showcase/index.json";
  if (path === "/api/evals/latest") return "/showcase/evals.json";
  const debate = path.match(/^\/api\/debates\/([\w-]+)$/);
  return debate ? `/showcase/${debate[1]}.json` : null;
}

export function memoUrl(id: string): string {
  return SHOWCASE ? `/showcase/${id}.md` : `${API_URL}/api/debates/${id}/memo.md`;
}

async function recorded<T>(path: string): Promise<T> {
  const file = recordedFile(path);
  const res = file ? await fetch(file) : null;
  if (!res?.ok) throw new Error("Not available in the recorded demo");
  return res.json() as Promise<T>;
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  if (SHOWCASE) return recorded<T>(path);
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: init?.body instanceof FormData ? init.headers : { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {}
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function usd(v: number | null | undefined, digits = 4): string {
  if (v === null || v === undefined) return "—";
  if (v === 0) return "$0.00";
  return `$${v.toFixed(v < 1 ? digits : 2)}`;
}

export function pct(v: number | null | undefined): string {
  return v === null || v === undefined ? "—" : `${Math.round(v * 100)}%`;
}

export function tokens(n: number): string {
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
}

export const SIDE_LABEL = { pro: "Proponent", con: "Opponent", tie: "Tie" } as const;
