/**
 * Thin fetch wrapper for the FastAPI backend.
 *
 * In dev, calls go through the Next.js rewrite (configured in
 * `next.config.ts`) which proxies `/api/*` to `http://127.0.0.1:8001`.
 */

export type Json = Record<string, unknown> | unknown[];

export async function api<T = Json>(
  path: string,
  init?: RequestInit
): Promise<T> {
  const url = path.startsWith("/api") ? path : `/api${path}`;
  const res = await fetch(url, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`${res.status} ${res.statusText} for ${url}`);
  }
  return res.json() as Promise<T>;
}

export type Severity = "HIGH" | "MED" | "LOW";

export type CostBreakdown = {
  transfer?: number;
  wait?: number;
  savings?: number;
  components?: Record<string, unknown>;
  inputs?: Record<string, unknown>;
};

export type Decision = {
  kind: "imbalance" | "reroute";
  decision_id: string;
  action: "TRANSFER" | "REORDER" | "REROUTE" | "HOLD" | "SHELF_LIFE";
  severity: Severity;
  sku: string;
  sku_desc?: string | null;
  from_dc?: string | null;
  to_dc?: string | null;
  qty?: number;
  pallets?: number | null;
  one_liner: string;
  risk_score?: number;
  confidence?: "high" | "medium" | "low";
  days_of_supply_hot?: number | null;
  days_of_supply_cold?: number | null;
  daily_demand?: number;
  cost_breakdown?: CostBreakdown;
  inputs?: Record<string, unknown>;
  po_number?: string;
};

export type InboxKpis = {
  preventable_lift_usd: number;
  decisions_count: number;
  urgent_count: number;
  estimated_minutes_to_clear: number;
  hidden_inventory_value_usd: number;
  hidden_inventory_skus: number;
  open_pos: number;
  reroutes_recommended: number;
};

export type InboxResponse = {
  as_of: string | null;
  filter: string | null;
  kpis: InboxKpis;
  decisions: Decision[];
};

export type AgentStatus = {
  vertex_available: boolean;
  vertex_error: string | null;
  model: string;
  offline_mode: boolean;
};

export type HealthResponse = {
  status: string;
  service: string;
  version: string;
  data_freshness: string | null;
  duckdb_present: boolean;
  tables: Record<string, number>;
  warnings_count: number | null;
  inbox_files: string[];
  agent?: AgentStatus;
  checked_at: string;
};

export type ToolStep = {
  name: string;
  args: Record<string, unknown>;
  result: Record<string, unknown>;
  ms: number;
};

export type AgentResponse = {
  recommendation: string;
  rationale: string;
  tool_trace: ToolStep[];
  source: "live" | "cache" | "stub";
  model: string;
};

export type DecisionResponse = {
  decision: Decision;
  agent: AgentResponse;
  state: {
    status: string;
    actor?: string;
    updated_at?: string;
    outbox_file?: string | null;
    outbox_row?: number | null;
  };
};

export type RewindAggregate = {
  events_replayed: number;
  operational_chargebacks_total_usd: number;
  preventable_usd_copilot: number;
  preventable_usd_manual: number;
  additional_freight_usd: number;
  net_pnl_lift_usd: number;
  annual_chargeback_exposure_usd: number;
};

export type CauseRow = {
  cause_code: string;
  cause_desc: string;
  events: number;
  actual_usd: number;
  preventable_copilot_usd: number;
  preventable_manual_usd: number;
};

export type HeroCard = {
  chargeback_id: string;
  sku: string | null;
  dc: string | null;
  customer: string | null;
  cause_code: string;
  actual_chargeback_usd: number;
  copilot_action: string;
  copilot_estimated_savings: number;
  copilot_freight_cost: number;
  manual_action: string;
  manual_estimated_savings: number;
  confidence: number;
  doc_date: string;
};

export type RewindResponse = {
  aggregate: RewindAggregate;
  by_cause_code: CauseRow[];
  hero_cards: HeroCard[];
  config_hash: string;
  ran_at: string;
};

export type HoldsItem = {
  sku: string;
  dc: string;
  on_hand: number;
  available: number;
  allocated_holds: number;
  holds_pct: number;
  estimated_value_usd: number;
};

export type HoldsResponse = {
  summary: {
    total_skus_with_holds: number;
    total_units_on_hold: number;
    estimated_value_usd: number;
    threshold_pct: number;
  };
  items: HoldsItem[];
};

export type Reroute = {
  po_number: string;
  sku: string;
  qty: number;
  from_dc: string;
  to_dc: string;
  bound_dc_dos: number | null;
  target_dc_dos: number | null;
  one_liner: string;
};

export type OpenPo = {
  po_number: string;
  sku: string;
  sku_desc: string | null;
  qty: number;
  bound_for_dc: string | null;
  promised_ship: string | null;
  vendor_id: string | null;
};

export type InboundResponse = {
  open_pos: OpenPo[];
  reroute_recommendations: Reroute[];
};

export type OtifRow = {
  customer_key: string;
  score: number;
  threshold: number;
  gap_to_threshold: number;
  sample_lines: number;
  last_chargeback_usd: number;
  tpr_exposure_usd: number;
  on_time_rate: number;
  fill_rate: number;
};

export type OtifResponse = {
  lookback_days: number;
  customers: OtifRow[];
};

export type PatternsResponse = {
  filters: { operational_only: boolean; preventable_only: boolean; since_days: number };
  panels: {
    top_causes: { cause_code: string; cause_desc: string; n: number; total_usd: number }[];
    top_customers: { customer_id: string; n: number; total_usd: number }[];
    top_skus: { sku_desc: string; n: number; total_usd: number }[];
    dc_cause_heatmap: { dc: string; cause_code: string; total_usd: number }[];
    monthly_trend: { month: string; total_usd: number; n: number }[];
  };
  totals: { events: number; total_usd: number };
};

export type AskResponse = {
  question: string;
  mode: string;
  recommendation: string;
  rationale: string;
  tool_trace: ToolStep[];
  source: "live" | "cache" | "stub";
  model: string;
};

export type SqlResponse = {
  sql: string;
  rows: Record<string, unknown>[];
  columns: string[];
  row_count: number;
  truncated: boolean;
  elapsed_ms: number;
  error: string | null;
  summary: string | null;
};

export const fmtUsd = (n: number | null | undefined, opts?: { compact?: boolean }) => {
  if (n == null || Number.isNaN(n)) return "—";
  if (opts?.compact && Math.abs(n) >= 1_000_000)
    return `$${(n / 1_000_000).toFixed(1)}M`;
  if (opts?.compact && Math.abs(n) >= 1_000)
    return `$${(n / 1_000).toFixed(0)}K`;
  return `$${n.toLocaleString(undefined, {
    maximumFractionDigits: 0,
  })}`;
};

export const fmtNum = (n: number | null | undefined) =>
  n == null || Number.isNaN(n) ? "—" : n.toLocaleString();

export const fmtPct = (n: number | null | undefined, digits = 1) =>
  n == null || Number.isNaN(n) ? "—" : `${(n * 100).toFixed(digits)}%`;
