"use client";

import useSWR from "swr";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Sparkles, Rewind as RewindIcon } from "lucide-react";
import { api, fmtNum, fmtUsd, type RewindResponse } from "@/lib/api";
import { KpiBadge } from "./KpiBadge";

const fetcher = <T,>(url: string) => api<T>(url);

export function RewindClient() {
  const { data } = useSWR<RewindResponse>("/api/rewind", fetcher, {
    refreshInterval: 0,
  });
  const [activeHero, setActiveHero] = useState<string | null>(null);

  if (!data) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-12 w-2/3" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  const a = data.aggregate;
  const causeRows = data.by_cause_code.map((r) => ({
    name: `${r.cause_code} · ${r.cause_desc}`,
    code: r.cause_code,
    actual: r.actual_usd,
    copilot: r.preventable_copilot_usd,
    manual: r.preventable_manual_usd,
  }));

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            2024 backtest
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Rewind: what would Copilot have done?
          </h1>
          <p className="text-sm text-muted-foreground mt-1 max-w-xl">
            For every operational chargeback in 2024 we replay the engine 14 days
            before doc_date and compare its action vs. the manual baseline.
            Numbers are anchored to actual chargeback dollars; preventability is
            cause-code weighted from <code>config.yaml</code>.
          </p>
        </div>
        <div className="text-right text-[11px] text-muted-foreground font-mono">
          <div>config: {data.config_hash}</div>
          <div>ran: {new Date(data.ran_at).toLocaleString()}</div>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiBadge
          label="Operational chargebacks"
          value={fmtUsd(a.operational_chargebacks_total_usd, { compact: true })}
          sub={`${fmtNum(a.events_replayed)} events replayed`}
          hint="Filtered to operational causes only (TPR / commercial credits removed)."
        />
        <KpiBadge
          label="Copilot preventable"
          value={fmtUsd(a.preventable_usd_copilot, { compact: true })}
          accent="green"
          hint="Cause-code weighted prevention from config.yaml."
        />
        <KpiBadge
          label="Manual baseline"
          value={fmtUsd(a.preventable_usd_manual, { compact: true })}
          accent="amber"
          hint="What today's reactive ops process would catch."
        />
        <KpiBadge
          label="Net P&L lift"
          value={fmtUsd(a.net_pnl_lift_usd, { compact: true })}
          accent="green"
          sub={`Annual exposure ~ ${fmtUsd(a.annual_chargeback_exposure_usd, { compact: true })}`}
          hint="Copilot prevention - Manual prevention - Additional freight."
        />
      </section>

      <section className="rounded-lg border border-border/60 bg-card/30 p-4">
        <div className="mb-3 flex items-center gap-2 text-sm font-medium">
          <Sparkles className="h-4 w-4 text-emerald-400" />
          Preventable by cause code (USD)
        </div>
        <div className="h-72">
          <ResponsiveContainer>
            <BarChart data={causeRows} layout="vertical" margin={{ left: 80 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
              <XAxis type="number" tickFormatter={(v) => fmtUsd(v, { compact: true })} />
              <YAxis dataKey="name" type="category" width={220} tick={{ fontSize: 11 }} />
              <ReTooltip
                formatter={(v) => fmtUsd(Number(v))}
                contentStyle={{
                  background: "hsl(var(--popover))",
                  border: "1px solid hsl(var(--border))",
                  fontSize: 12,
                }}
              />
              <Legend />
              <Bar dataKey="copilot" name="Copilot" fill="#10b981" />
              <Bar dataKey="manual" name="Manual" fill="#f59e0b" />
              <Bar dataKey="actual" name="Actual chargeback" fill="#475569" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium">
          <RewindIcon className="h-4 w-4 text-emerald-400" />
          Hero counterfactuals
          <Badge variant="outline" className="text-[10px]">
            top {data.hero_cards.length}
          </Badge>
        </div>
        <ul className="grid gap-3 md:grid-cols-2">
          {data.hero_cards.map((h) => {
            const open = activeHero === h.chargeback_id;
            return (
              <li
                key={h.chargeback_id}
                className="rounded-lg border border-border/60 bg-card/30 p-4 hover:bg-card/40 transition cursor-pointer"
                onClick={() =>
                  setActiveHero(open ? null : h.chargeback_id)
                }
              >
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold">
                      {h.customer ?? "—"} · {h.dc ?? "—"}
                    </div>
                    <div className="text-[11px] font-mono text-muted-foreground">
                      {h.chargeback_id} · {h.cause_code} · {h.doc_date}
                    </div>
                    <div className="text-xs mt-2 text-muted-foreground line-clamp-2">
                      <span className="text-foreground">SKU:</span> {h.sku}
                    </div>
                  </div>
                  <div className="text-right">
                    <div className="text-[10px] uppercase text-muted-foreground">
                      Actual chargeback
                    </div>
                    <div className="font-mono text-sm">
                      {fmtUsd(h.actual_chargeback_usd)}
                    </div>
                    <div className="text-[10px] uppercase mt-1.5 text-muted-foreground">
                      Copilot saves
                    </div>
                    <div className="font-mono text-sm text-emerald-400">
                      {fmtUsd(h.copilot_estimated_savings)}
                    </div>
                  </div>
                </div>
                {open && (
                  <div className="mt-3 grid grid-cols-2 gap-3 text-[11px] text-muted-foreground border-t border-border/40 pt-3">
                    <div>
                      <div className="font-semibold text-foreground">
                        Copilot would have:
                      </div>
                      <div>{h.copilot_action}</div>
                      <div className="mt-1.5 font-mono">
                        freight cost: {fmtUsd(h.copilot_freight_cost)}
                      </div>
                    </div>
                    <div>
                      <div className="font-semibold text-foreground">
                        Manual baseline:
                      </div>
                      <div>{h.manual_action}</div>
                      <div className="mt-1.5 font-mono">
                        confidence: {(h.confidence * 100).toFixed(0)}%
                      </div>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
