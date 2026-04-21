"use client";

import useSWR from "swr";
import { useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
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
import { CalibrationBanner } from "./CalibrationBanner";
import { KpiBadge } from "./KpiBadge";
import { PageHeader } from "./PageHeader";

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
  const causeRows = data.by_cause_code
    .map((r) => ({
      name: r.cause_code,
      desc: r.cause_desc,
      actual: r.actual_usd,
      copilot: r.preventable_copilot_usd,
      manual: r.preventable_manual_usd,
    }))
    .sort((x, y) => y.copilot - x.copilot);
  // Dynamic height: each cause-code row gets its own comfortable slot so
  // bars stay thick and labels never collide.
  const chartHeight = Math.max(280, causeRows.length * 54 + 40);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="2024 backtest"
        title="Rewind: what would Flux have done?"
        description={
          <>
            For every operational chargeback in 2024 we replay the engine 14 days
            before doc_date and compare its action vs. the manual baseline.
            Numbers are anchored to actual chargeback dollars; preventability is
            cause-code weighted from <code className="font-mono text-[12px]">config.yaml</code>.
          </>
        }
        actions={
          <div className="text-right text-[11px] font-mono text-muted-foreground">
            <div>config: {data.config_hash}</div>
            <div>ran: {new Date(data.ran_at).toLocaleString()}</div>
          </div>
        }
      />

      <CalibrationBanner />

      <section className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiBadge
          label="Operational chargebacks"
          value={fmtUsd(a.operational_chargebacks_total_usd, { compact: true })}
          sub={`${fmtNum(a.events_replayed)} events replayed`}
          hint="Filtered to operational causes only (TPR / commercial credits removed)."
        />
        <KpiBadge
          label="Flux preventable"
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
          hint="Flux prevention - Manual prevention - Additional freight."
        />
      </section>

      <section className="rounded-xl border border-border/60 bg-card/80 p-4 shadow-sm dark:bg-card/60">
        <div className="mb-1 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Sparkles className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
            Preventable by cause code
          </div>
          <div className="text-[11px] text-muted-foreground">
            USD, sorted by Flux prevention
          </div>
        </div>
        <p className="mb-4 text-[11.5px] text-muted-foreground">
          Actual chargeback dollars vs. what Flux would have prevented vs. the
          manual baseline, grouped by the 2024 cause code.
        </p>
        <div style={{ height: chartHeight }} className="w-full">
          <ResponsiveContainer>
            <BarChart
              data={causeRows}
              layout="vertical"
              margin={{ top: 8, right: 32, bottom: 8, left: 8 }}
              barCategoryGap={14}
              barGap={3}
            >
              <CartesianGrid
                horizontal={false}
                strokeDasharray="2 4"
                stroke="var(--border)"
                strokeOpacity={0.55}
              />
              <XAxis
                type="number"
                tickFormatter={(v) => fmtUsd(v, { compact: true })}
                stroke="var(--muted-foreground)"
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                dataKey="name"
                type="category"
                width={96}
                stroke="var(--muted-foreground)"
                tick={{
                  fontSize: 12,
                  fill: "var(--foreground)",
                  fontWeight: 600,
                }}
                axisLine={false}
                tickLine={false}
              />
              <ReTooltip
                cursor={{ fill: "var(--muted)", opacity: 0.35 }}
                contentStyle={{
                  background: "var(--popover)",
                  color: "var(--popover-foreground)",
                  border: "1px solid var(--border)",
                  borderRadius: 10,
                  fontSize: 12,
                  padding: "8px 12px",
                  boxShadow: "0 10px 30px -15px rgba(0,0,0,0.25)",
                }}
                labelFormatter={(label, payload) => {
                  const p = payload?.[0]?.payload as
                    | { desc?: string }
                    | undefined;
                  return p?.desc ? `${label} — ${p.desc}` : String(label);
                }}
                formatter={(v, name) => [fmtUsd(Number(v)), name as string]}
              />
              <Legend
                wrapperStyle={{ fontSize: 12, paddingTop: 8 }}
                iconType="circle"
                iconSize={9}
              />
              <Bar
                dataKey="copilot"
                name="Flux prevention"
                fill="var(--chart-3)"
                radius={[0, 6, 6, 0]}
                maxBarSize={14}
              />
              <Bar
                dataKey="manual"
                name="Manual baseline"
                fill="var(--chart-2)"
                radius={[0, 6, 6, 0]}
                maxBarSize={14}
              />
              <Bar
                dataKey="actual"
                name="Actual chargeback"
                fill="var(--chart-4)"
                radius={[0, 6, 6, 0]}
                maxBarSize={14}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
        {/* Cause code legend so short codes are self-describing. */}
        <div className="mt-2 grid grid-cols-1 gap-x-6 gap-y-1 border-t border-border/40 pt-3 text-[11px] text-muted-foreground sm:grid-cols-2 lg:grid-cols-3">
          {causeRows.map((r) => (
            <div key={r.name} className="flex items-baseline gap-2">
              <span className="font-mono font-semibold text-foreground/90">
                {r.name}
              </span>
              <span className="truncate">{r.desc}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center gap-2 text-sm font-medium">
          <RewindIcon className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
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
                className="rounded-xl border border-border/60 bg-card/80 p-4 shadow-sm transition hover:border-border hover:shadow-md cursor-pointer dark:bg-card/60 dark:hover:bg-card/80"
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
                      Flux saves
                    </div>
                    <div className="font-mono text-sm text-emerald-600 dark:text-emerald-400">
                      {fmtUsd(h.copilot_estimated_savings)}
                    </div>
                  </div>
                </div>
                {open && (
                  <div className="mt-3 grid grid-cols-2 gap-3 text-[11px] text-muted-foreground border-t border-border/40 pt-3">
                    <div>
                      <div className="font-semibold text-foreground">
                        Flux would have:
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
