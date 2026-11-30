export type Side = "pro" | "con";
export type Winner = Side | "tie";

export interface Source {
  id: string;
  url: string;
  title: string;
  snippet: string;
  origin: "web" | "upload" | "fake";
}

export interface Turn {
  id: string;
  round: number;
  round_name: string;
  side: Side;
  text: string;
  cited: string[];
}

export interface ClaimFlag {
  turn_id: string;
  claim: string;
  cited_sources: string[];
  status: "supported" | "unsupported" | "uncited";
  note: string;
}

export interface SideScores {
  argument_strength: number;
  evidence_quality: number;
  rebuttal: number;
  fallacies: string[];
  fallacy_penalty: number;
}

export interface Verdict {
  judge_model: string;
  order: "pro_first" | "con_first";
  pro: SideScores;
  con: SideScores;
  winner: Winner;
  confidence: number;
  rationale: string;
  decisive_points: string[];
  claim_flags: ClaimFlag[];
  recommendation: string;
  risks: string[];
  would_change: string[];
}

export interface BiasReport {
  swap_consistent: boolean | null;
  swap_winner: Winner | null;
  panel: Verdict[];
  panel_agreement: number | null;
}

export interface DebateConfig {
  motion: string;
  context: string;
  rounds: number;
  research: "web" | "uploads" | "none";
  position_swap: boolean;
  judge_panel: boolean;
  upload_ids: string[];
}

export interface DebateState {
  id: string;
  config: DebateConfig | null;
  sources: Source[];
  turns: Turn[];
  verdict: Verdict | null;
  bias: BiasReport;
  memo: string;
  status: "queued" | "running" | "done" | "error";
  error: string;
}

export interface RoleCost {
  calls: number;
  input_tokens: number;
  output_tokens: number;
  web_searches: number;
  cost_usd: number | null;
  latency_ms: number;
  models: string[];
}

export interface CostSummary {
  total_usd: number | null;
  input_tokens: number;
  output_tokens: number;
  calls: number;
  by_role: Record<string, RoleCost>;
}

export interface DebateListItem {
  id: string;
  motion: string;
  status: DebateState["status"];
  created_at: string;
  winner: Winner | null;
  confidence: number | null;
  swap_consistent: boolean | null;
  rounds: number | null;
  cost_usd: number | null;
}

export interface RoleModel {
  provider: "anthropic" | "openai" | "custom" | "fake";
  model: string;
}

export interface PublicSettings {
  anthropic_api_key: string;
  openai_api_key: string;
  custom_api_key: string;
  custom_base_url: string;
  monthly_budget_usd: number;
  models: Record<string, RoleModel>;
  key_sources: Record<"anthropic" | "openai" | "custom", "settings" | "env" | "">;
}

export interface Estimate {
  total_usd: number | null;
  from_history: boolean;
  lines: { role: string; calls: number; model: string; cost_usd: number | null }[];
}
