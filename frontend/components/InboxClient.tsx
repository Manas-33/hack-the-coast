"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import useSWR from "swr";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";
import { Filter, RefreshCw, Download, Sparkles, Calendar } from "lucide-react";
import {
  api,
  fmtNum,
  fmtPct,
  fmtUsd,
  type Decision,
  type HealthResponse,
  type InboxResponse,
  type Severity,
} from "@/lib/api";
import { KpiBadge } from "./KpiBadge";
import { RiskScoreBadge } from "./RiskScoreBadge";
import { SeverityDot } from "./SeverityDot";
import { DecisionDrawer } from "./DecisionDrawer";

const fetcher = <T,>(url: string) => api<T>(url);

const SEVERITY_FILTERS: (Severity | "ALL")[] = ["ALL", "HIGH", "MED", "LOW"];

export function InboxClient({
  initialInbox,
  initialHealth,
}: {
  initialInbox: InboxResponse | null;
  initialHealth: HealthResponse | null;
}) {
  const [filter, setFilter] = useState<Severity | "ALL">("ALL");
  const [asOf, setAsOf] = useState<string | null>(null);
  const [selected, setSelected] = useState<Decision | null>(null);
  const [cursor, setCursor] = useState(0);

  const inboxUrl = useMemo(() => {
    const params = new URLSearchParams();
    if (filter !== "ALL") params.set("severity", filter);
    if (asOf) params.set("as_of", asOf);
    const q = params.toString();
    return `/api/inbox${q ? `?${q}` : ""}`;
  }, [filter, asOf]);

  const { data: inbox, mutate, isValidating } = useSWR<InboxResponse>(
    inboxUrl,
    fetcher,
    { fallbackData: initialInbox ?? undefined, refreshInterval: 30_000 }
  );
  const { data: health } = useSWR<HealthResponse>("/api/health", fetcher, {
    fallbackData: initialHealth ?? undefined,
    refreshInterval: 60_000,
  });

  const decisions = inbox?.decisions ?? [];
  const kpis = inbox?.kpis;

  const onApprove = useCallback(
    async (d: Decision) => {
      try {
        const r = await api<{ outbox_file: string; outbox_row: number }>(
          `/api/decision/${d.decision_id}/approve`,
          { method: "POST", body: JSON.stringify({}) }
        );
        toast.success(
          `Approved · row ${r.outbox_row} -> ${r.outbox_file?.split("/").pop()}`
        );
        mutate();
      } catch (e) {
        toast.error(`Approve failed: ${e}`);
      }
    },
    [mutate]
  );

  const onReject = useCallback(
    async (d: Decision) => {
      try {
        await api(`/api/decision/${d.decision_id}/reject`, {
          method: "POST",
          body: JSON.stringify({ reason: "rejected from inbox" }),
        });
        toast(`Rejected ${d.decision_id}`);
        mutate();
      } catch (e) {
        toast.error(`Reject failed: ${e}`);
      }
    },
    [mutate]
  );

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA") return;
      if (decisions.length === 0) return;

      const k = e.key.toLowerCase();
      if (k === "j") {
        e.preventDefault();
        setCursor((c) => Math.min(c + 1, decisions.length - 1));
      } else if (k === "k") {
        e.preventDefault();
        setCursor((c) => Math.max(c - 1, 0));
      } else if (k === "enter" || k === "e") {
        e.preventDefault();
        setSelected(decisions[cursor]);
      } else if (k === "a") {
        e.preventDefault();
        onApprove(selected ?? decisions[cursor]);
      } else if (k === "r") {
        e.preventDefault();
        onReject(selected ?? decisions[cursor]);
      } else if (k === "escape") {
        if (selected) setSelected(null);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [decisions, cursor, onApprove, onReject, selected]);

  async function downloadDailyBrief() {
    try {
      const res = await api<{
        kind: string;
        outbox_file: string;
        rows_written: number;
      }>("/api/export/daily_brief", { method: "POST", body: JSON.stringify({}) });
      toast.success(
        `Daily brief written · ${res.rows_written} rows -> ${res.outbox_file
          ?.split("/")
          .pop()}`
      );
      window.open("/api/export/daily_brief/file", "_blank");
    } catch (e) {
      toast.error(`Export failed: ${e}`);
    }
  }

  const agentOk = health?.agent?.vertex_available;
  const freshness = health?.data_freshness;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Decision queue
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Today&apos;s preventable revenue
          </h1>
          <div className="mt-1 flex items-center gap-3 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1">
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  agentOk ? "bg-emerald-500" : "bg-amber-500"
                }`}
              />
              Agent: {agentOk ? "Vertex AI live" : "offline / cached"}
            </span>
            <span>· Data freshness: {freshness ?? "unknown"}</span>
            <span>· As of {inbox?.as_of ?? "—"}</span>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="outline"
            onClick={() => mutate()}
            disabled={isValidating}
          >
            <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
            Refresh
          </Button>
          <Button size="sm" variant="outline" onClick={downloadDailyBrief}>
            <Download className="mr-1.5 h-3.5 w-3.5" />
            Export daily brief
          </Button>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiBadge
          label="Preventable lift (annualised)"
          value={fmtUsd(kpis?.preventable_lift_usd, { compact: true })}
          accent="green"
          hint="Net P&L lift from a 2024 backtest of operational chargebacks the Copilot would have prevented (cause-code weighted), minus added freight."
        />
        <KpiBadge
          label="Decisions in queue"
          value={fmtNum(kpis?.decisions_count)}
          sub={`${kpis?.urgent_count ?? 0} urgent`}
          accent={kpis?.urgent_count ? "amber" : "neutral"}
          hint="Imbalance + reroute decisions ranked by risk score."
        />
        <KpiBadge
          label="Hidden inventory"
          value={fmtUsd(kpis?.hidden_inventory_value_usd, { compact: true })}
          sub={`${kpis?.hidden_inventory_skus ?? 0} SKUs on salesperson holds`}
          hint="Allocated-but-not-shipped inventory invisible to fulfilment ops."
        />
        <KpiBadge
          label="Inbound to reroute"
          value={fmtNum(kpis?.reroutes_recommended)}
          sub={`${kpis?.open_pos ?? 0} open POs`}
          hint="POs already in transit that should land at a different DC."
        />
      </section>

      <section className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Filter className="h-3.5 w-3.5 text-muted-foreground" />
          {SEVERITY_FILTERS.map((s) => (
            <button
              key={s}
              onClick={() => {
                setFilter(s);
                setCursor(0);
              }}
              className={`rounded-md border px-2.5 py-1 text-xs font-medium transition ${
                filter === s
                  ? "border-primary/50 bg-primary/10 text-primary"
                  : "border-border/50 text-muted-foreground hover:text-foreground hover:bg-muted/30"
              }`}
            >
              {s}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          <Calendar className="h-3.5 w-3.5" />
          <input
            type="date"
            value={asOf ?? ""}
            onChange={(e) => setAsOf(e.target.value || null)}
            className="rounded-md border border-border/60 bg-background px-2 py-1 font-mono text-[11px] focus:outline-none focus:ring-1 focus:ring-ring"
          />
          {asOf && (
            <button
              onClick={() => setAsOf(null)}
              className="text-xs text-muted-foreground hover:text-foreground"
            >
              clear
            </button>
          )}
          <span className="ml-3 hidden md:inline">
            <kbd className="font-mono">J/K</kbd> nav · <kbd>Enter</kbd> open ·{" "}
            <kbd>A</kbd> approve · <kbd>R</kbd> reject
          </span>
        </div>
      </section>

      <section className="rounded-lg border border-border/60 bg-card/30">
        {decisions.length === 0 ? (
          inbox ? (
            <div className="flex flex-col items-center gap-2 px-6 py-16 text-center">
              <Sparkles className="h-6 w-6 text-emerald-500" />
              <div className="text-sm font-medium">Inbox zero</div>
              <p className="text-xs text-muted-foreground max-w-sm">
                No decisions match the current filter. Open the historical
                replay (Rewind) to see what the Copilot would have done in 2024.
              </p>
            </div>
          ) : (
            <div className="space-y-2 p-4">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-14 w-full" />
              ))}
            </div>
          )
        ) : (
          <ul className="divide-y divide-border/50">
            {decisions.map((d, i) => (
              <InboxRow
                key={d.decision_id}
                d={d}
                active={i === cursor}
                onClick={() => {
                  setCursor(i);
                  setSelected(d);
                }}
                onApprove={() => onApprove(d)}
                onReject={() => onReject(d)}
              />
            ))}
          </ul>
        )}
      </section>

      <DecisionDrawer
        decision={selected}
        onClose={() => setSelected(null)}
      />
    </div>
  );
}

function InboxRow({
  d,
  active,
  onClick,
  onApprove,
  onReject,
}: {
  d: Decision;
  active: boolean;
  onClick: () => void;
  onApprove: () => void;
  onReject: () => void;
}) {
  const savings = d.cost_breakdown?.savings;
  return (
    <li
      onClick={onClick}
      className={`group flex cursor-pointer items-center gap-4 px-4 py-3 transition ${
        active ? "bg-muted/40" : "hover:bg-muted/20"
      }`}
    >
      <SeverityDot severity={d.severity} />
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold">{d.action}</span>
          <span className="font-mono text-xs text-muted-foreground">{d.sku}</span>
          {d.from_dc && d.to_dc && (
            <span className="text-xs text-muted-foreground">
              {d.from_dc} → {d.to_dc}
            </span>
          )}
          {d.qty != null && (
            <Badge variant="secondary" className="text-[10px]">
              {fmtNum(d.qty)} u
            </Badge>
          )}
          <Badge variant="outline" className="text-[10px] capitalize">
            {d.kind}
          </Badge>
        </div>
        <div className="mt-0.5 truncate text-xs text-muted-foreground">
          {d.one_liner}
        </div>
      </div>
      <div className="flex items-center gap-3">
        {savings != null && savings > 0 && (
          <div className="text-right">
            <div className="text-[10px] uppercase text-muted-foreground">
              Savings
            </div>
            <div className="font-mono text-sm text-emerald-400">
              {fmtUsd(savings)}
            </div>
          </div>
        )}
        <RiskScoreBadge
          score={d.risk_score}
          weights={d.inputs?.config_weights as Record<string, number>}
        />
        <Badge variant="outline" className="text-[10px]">
          {d.confidence ?? "med"}
        </Badge>
        <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition">
          <Button
            size="sm"
            variant="outline"
            className="h-7 text-[11px]"
            onClick={(e) => {
              e.stopPropagation();
              onApprove();
            }}
          >
            Approve
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className="h-7 text-[11px]"
            onClick={(e) => {
              e.stopPropagation();
              onReject();
            }}
          >
            Reject
          </Button>
        </div>
      </div>
    </li>
  );
}

// satisfy unused-import detector for fmtPct shared lib
void fmtPct;
