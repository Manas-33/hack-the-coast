"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import { Skeleton } from "@/components/ui/skeleton";
import { api, fmtNum, fmtPct, fmtUsd, type HoldsResponse } from "@/lib/api";
import { KpiBadge } from "./KpiBadge";

const fetcher = <T,>(url: string) => api<T>(url);

export function HoldsClient() {
  const [pct, setPct] = useState(0.10);
  const url = useMemo(() => `/api/holds?threshold_pct=${pct}`, [pct]);
  const { data } = useSWR<HoldsResponse>(url, fetcher);

  if (!data) return <Skeleton className="h-72 w-full" />;

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            Hidden inventory
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Salesperson holds &amp; trapped stock
          </h1>
          <p className="text-sm text-muted-foreground mt-1 max-w-xl">
            Inventory is allocated against open salesperson holds and is
            invisible to fulfilment. Reviewing these holds frees usable stock
            without touching any PO.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Hold ratio threshold</span>
          <select
            value={pct}
            onChange={(e) => setPct(Number(e.target.value))}
            className="rounded-md border border-border/60 bg-background px-2 py-1 font-mono text-[11px]"
          >
            <option value={0.05}>≥ 5%</option>
            <option value={0.10}>≥ 10%</option>
            <option value={0.20}>≥ 20%</option>
            <option value={0.50}>≥ 50%</option>
          </select>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-3 md:grid-cols-3">
        <KpiBadge
          label="SKUs with holds"
          value={fmtNum(data.summary.total_skus_with_holds)}
          accent="amber"
        />
        <KpiBadge
          label="Units on hold"
          value={fmtNum(data.summary.total_units_on_hold)}
          accent="amber"
        />
        <KpiBadge
          label="Estimated value trapped"
          value={fmtUsd(data.summary.estimated_value_usd, { compact: true })}
          accent="green"
        />
      </section>

      <div className="rounded-lg border border-border/60 bg-card/30 overflow-hidden">
        <table className="w-full text-[12px]">
          <thead className="bg-muted/30 text-muted-foreground">
            <tr className="text-left">
              <th className="px-3 py-2">SKU</th>
              <th className="px-3 py-2">DC</th>
              <th className="px-3 py-2 text-right">On hand</th>
              <th className="px-3 py-2 text-right">Available</th>
              <th className="px-3 py-2 text-right">Allocated holds</th>
              <th className="px-3 py-2 text-right">Hold %</th>
              <th className="px-3 py-2 text-right">Est. value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/40">
            {data.items.map((h, i) => (
              <tr key={`${h.sku}-${h.dc}-${i}`} className="hover:bg-muted/20">
                <td className="px-3 py-2 font-mono">{h.sku}</td>
                <td className="px-3 py-2">{h.dc}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums">
                  {fmtNum(h.on_hand)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">
                  {fmtNum(h.available)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-amber-400">
                  {fmtNum(h.allocated_holds)}
                </td>
                <td className="px-3 py-2 text-right font-mono">{fmtPct(h.holds_pct)}</td>
                <td className="px-3 py-2 text-right font-mono text-emerald-400">
                  {fmtUsd(h.estimated_value_usd)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
