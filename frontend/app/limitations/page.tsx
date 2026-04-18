import { ShieldAlert, CheckCircle2, AlertTriangle } from "lucide-react";

const HONEST_ABOUT = [
  {
    icon: CheckCircle2,
    title: "What we built",
    items: [
      "Full ingestion pipeline over the 11 PoP source files (DuckDB-backed, deterministic).",
      "Backward inventory reconstruction with confidence decay (no live ERP read needed).",
      "Cause-code-weighted backtest of 2024 chargebacks with hero counterfactuals.",
      "Decision engine: imbalances, inbound reroutes, hidden-inventory holds.",
      "Vertex AI gemini-3.1-pro-preview agent with curated tools + auditable NL→SQL.",
      "Excel file-in / file-out exports compatible with PoP's on-prem ERP workflow.",
    ],
  },
  {
    icon: AlertTriangle,
    title: "What we did not build (yet)",
    items: [
      "Live SalesPad / Microsoft Dynamics GP integration — out of scope for hackathon (file drops only).",
      "Real-time webhook-driven inbox; today's data refresh is on-demand or every 30s SWR.",
      "Vendor-side (FOB origin) carrier API integration; FDA holds are extracted from Remarks only.",
      "Per-truck routing optimisation; we model freight cost from a config table, not real rate sheets.",
      "Multi-tenant authentication; demo is single-machine, single-user.",
    ],
  },
  {
    icon: ShieldAlert,
    title: "Trust & guardrails",
    items: [
      "No write paths to PoP infrastructure. Every approved action lands in /outbox/*.xlsx for ops review.",
      "NL→SQL is sandboxed: read-only DuckDB connection, single SELECT, 200-row cap, statement timeout.",
      "Service-account auth for Vertex AI; no API keys in code or .env.",
      "Every LLM response is cached on disk so the demo runs even if Vertex AI is unreachable.",
      "Tool trace and rationale shown for every recommendation — no black-box approvals.",
    ],
  },
];

export default function LimitationsPage() {
  return (
    <div className="space-y-6">
      <header>
        <div className="text-xs uppercase tracking-wider text-muted-foreground">
          Domain honesty
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">
          What this Copilot is — and isn&apos;t
        </h1>
        <p className="text-sm text-muted-foreground mt-1 max-w-2xl">
          Hackathon judges have heard a hundred &ldquo;AI agent&rdquo; pitches.
          Here is exactly what is real today, what we deliberately scoped out,
          and the guardrails that make this safe to deploy on a Monday.
        </p>
      </header>

      <section className="grid gap-4 md:grid-cols-3">
        {HONEST_ABOUT.map((card) => {
          const Icon = card.icon;
          return (
            <div
              key={card.title}
              className="rounded-lg border border-border/60 bg-card/30 p-4 space-y-3"
            >
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Icon className="h-4 w-4 text-emerald-400" />
                {card.title}
              </div>
              <ul className="space-y-2 text-[12px] text-muted-foreground leading-snug">
                {card.items.map((item) => (
                  <li key={item} className="flex gap-2">
                    <span className="text-emerald-500/80">•</span>
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </section>

      <section className="rounded-lg border border-border/60 bg-card/20 p-5">
        <div className="text-sm font-semibold mb-2">
          Path to Monday — what we ship first if PoP picks us
        </div>
        <ol className="list-decimal pl-6 text-[12.5px] text-muted-foreground space-y-1.5">
          <li>
            Land the file-in/file-out drop into a shared SMB folder PoP&apos;s
            ops already uses. No ERP API required.
          </li>
          <li>
            Extend extractors to PoP&apos;s actual Remarks vocabulary; calibrate
            cause-code preventability against 2025 disputes.
          </li>
          <li>
            Pilot with one DC and one customer (Walmart or Costco). Compare
            Copilot&apos;s recommendations vs. ops decisions for 30 days, on
            paper.
          </li>
          <li>
            If the backtest holds (≥60% of the projected lift), wire the
            outbox files into SalesPad transfer/PO creation as a one-click
            import.
          </li>
        </ol>
      </section>
    </div>
  );
}
