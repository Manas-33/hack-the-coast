"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { api, fmtNum, fmtUsd, type PatternsResponse } from "@/lib/api";

const fetcher = <T,>(url: string) => api<T>(url);

export function PatternsClient() {
  const [opOnly, setOpOnly] = useState(true);
  const [prevOnly, setPrevOnly] = useState(false);
  const [since, setSince] = useState(540);

  const url = useMemo(() => {
    const p = new URLSearchParams({
      operational_only: String(opOnly),
      preventable_only: String(prevOnly),
      since_days: String(since),
    });
    return `/api/patterns?${p}`;
  }, [opOnly, prevOnly, since]);

  const { data } = useSWR<PatternsResponse>(url, fetcher);

  if (!data) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-12 w-1/2" />
        <Skeleton className="h-72 w-full" />
        <Skeleton className="h-72 w-full" />
      </div>
    );
  }

  const monthly = data.panels.monthly_trend.map((m) => ({
    month: m.month?.slice(0, 7) ?? m.month,
    total_usd: m.total_usd,
    n: m.n,
  }));

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-4">
        <div>
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Chargeback patterns
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Where the money goes
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            {fmtNum(data.totals.events)} events ·{" "}
            <span className="text-foreground">
              {fmtUsd(data.totals.total_usd)}
            </span>{" "}
            total under current filters.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <Toggle on={opOnly} setOn={setOpOnly} label="Operational only" />
          <Toggle on={prevOnly} setOn={setPrevOnly} label="Preventable only" />
          <select
            value={since}
            onChange={(e) => setSince(Number(e.target.value))}
            className="rounded-md border border-border/60 bg-background px-2 py-1 font-mono text-[11px]"
          >
            <option value={90}>last 90d</option>
            <option value={180}>last 180d</option>
            <option value={365}>last 365d</option>
            <option value={540}>last 540d</option>
            <option value={1095}>last 3y</option>
          </select>
        </div>
      </header>

      <section className="grid gap-4 lg:grid-cols-2">
        <Panel title="Top causes (USD)">
          <BarPanel
            data={data.panels.top_causes.map((r) => ({
              name: `${r.cause_code}`,
              full: r.cause_desc,
              value: r.total_usd,
              n: r.n,
            }))}
          />
        </Panel>
        <Panel title="Top customers (USD)">
          <BarPanel
            data={data.panels.top_customers.map((r) => ({
              name: r.customer_id ?? "—",
              value: r.total_usd,
              n: r.n,
            }))}
          />
        </Panel>
        <Panel title="Top SKUs (USD)">
          <BarPanel
            data={data.panels.top_skus.map((r) => ({
              name: (r.sku_desc || "—").slice(0, 32),
              value: r.total_usd,
              n: r.n,
            }))}
          />
        </Panel>
        <Panel title="Monthly trend">
          <div className="h-64">
            <ResponsiveContainer>
              <LineChart data={monthly}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tickFormatter={(v) => fmtUsd(v, { compact: true })} />
                <ReTooltip
                  formatter={(v) => fmtUsd(Number(v))}
                  contentStyle={{
                    background: "hsl(var(--popover))",
                    border: "1px solid hsl(var(--border))",
                    fontSize: 12,
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="total_usd"
                  stroke="#10b981"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </section>

      <section>
        <div className="text-sm font-medium mb-2">DC × Cause heatmap (USD)</div>
        <div className="overflow-x-auto">
          <Heatmap rows={data.panels.dc_cause_heatmap} />
        </div>
      </section>
    </div>
  );
}

function Toggle({
  on,
  setOn,
  label,
}: {
  on: boolean;
  setOn: (v: boolean) => void;
  label: string;
}) {
  return (
    <button
      onClick={() => setOn(!on)}
      className={`rounded-md border px-2.5 py-1 ${
        on
          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
          : "border-border/50 text-muted-foreground hover:text-foreground"
      }`}
    >
      {label}
    </button>
  );
}

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-border/60 bg-card/30 p-4">
      <div className="text-sm font-medium mb-3">{title}</div>
      {children}
    </div>
  );
}

function BarPanel({
  data,
}: {
  data: { name: string; value: number; n: number; full?: string }[];
}) {
  return (
    <div className="h-64">
      <ResponsiveContainer>
        <BarChart data={data} layout="vertical" margin={{ left: 60 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
          <XAxis type="number" tickFormatter={(v) => fmtUsd(v, { compact: true })} />
          <YAxis dataKey="name" type="category" width={140} tick={{ fontSize: 11 }} />
          <ReTooltip
            formatter={(v) => fmtUsd(Number(v))}
            labelFormatter={(_, payload) =>
              (payload?.[0]?.payload as { full?: string; name: string })?.full ??
              (payload?.[0]?.payload as { name: string })?.name
            }
            contentStyle={{
              background: "hsl(var(--popover))",
              border: "1px solid hsl(var(--border))",
              fontSize: 12,
            }}
          />
          <Bar dataKey="value" fill="#3b82f6" />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function Heatmap({
  rows,
}: {
  rows: { dc: string; cause_code: string; total_usd: number }[];
}) {
  const dcs = Array.from(new Set(rows.map((r) => r.dc ?? "—"))).sort();
  const causes = Array.from(new Set(rows.map((r) => r.cause_code ?? "—"))).sort();
  const map = new Map<string, number>();
  let max = 0;
  for (const r of rows) {
    const k = `${r.dc}::${r.cause_code}`;
    map.set(k, (map.get(k) ?? 0) + (r.total_usd ?? 0));
    if ((map.get(k) ?? 0) > max) max = map.get(k)!;
  }
  return (
    <table className="w-full border-separate border-spacing-1 text-[11px]">
      <thead>
        <tr>
          <th className="px-2 py-1 text-left text-muted-foreground">DC \ cause</th>
          {causes.map((c) => (
            <th key={c} className="px-2 py-1 text-left text-muted-foreground font-mono">
              {c}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {dcs.map((dc) => (
          <tr key={dc}>
            <td className="px-2 py-1 font-mono text-muted-foreground">{dc}</td>
            {causes.map((c) => {
              const v = map.get(`${dc}::${c}`) ?? 0;
              const intensity = max > 0 ? v / max : 0;
              return (
                <td
                  key={c}
                  className="rounded px-2 py-1 text-right font-mono tabular-nums"
                  style={{
                    background: `rgba(16,185,129,${0.05 + intensity * 0.4})`,
                    color: intensity > 0.4 ? "white" : "rgb(180,180,180)",
                  }}
                  title={`${dc} · ${c} · ${fmtUsd(v)}`}
                >
                  {v ? fmtUsd(v, { compact: true }) : "—"}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
