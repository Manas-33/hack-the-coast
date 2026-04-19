"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import { Skeleton } from "@/components/ui/skeleton";
import { api, fmtNum, fmtPct, fmtUsd, type HoldsResponse } from "@/lib/api";
import { KpiBadge } from "./KpiBadge";
import { PageHeader } from "./PageHeader";

const fetcher = <T,>(url: string) => api<T>(url);

export function HoldsClient() {
  const [pct, setPct] = useState(0.10);
  const url = useMemo(() => `/api/holds?threshold_pct=${pct}`, [pct]);
  const { data } = useSWR<HoldsResponse>(url, fetcher);

  if (!data) return <Skeleton className="h-72 w-full" />;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Hidden inventory"
        title="Salesperson holds & trapped stock"
        description="Inventory is allocated against open salesperson holds and is invisible to fulfilment. Reviewing these holds frees usable stock without touching any PO."
        actions={
          <div className="flex items-center gap-2 text-xs">
            <span className="text-muted-foreground">Hold ratio threshold</span>
            <select
              value={pct}
              onChange={(e) => setPct(Number(e.target.value))}
              className="rounded-md border border-border/60 bg-background px-2 py-1 font-mono text-[11px] focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value={0.05}>≥ 5%</option>
              <option value={0.1}>≥ 10%</option>
              <option value={0.2}>≥ 20%</option>
              <option value={0.5}>≥ 50%</option>
            </select>
          </div>
        }
      />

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

      <div className="overflow-hidden rounded-xl border border-border/60 bg-card/80 shadow-sm dark:bg-card/60">
        <table className="w-full text-[12px]">
          <thead className="bg-muted/40 text-muted-foreground">
            <tr className="text-left">
              <th className="px-3 py-2 font-medium">SKU</th>
              <th className="px-3 py-2 font-medium">DC</th>
              <th className="px-3 py-2 text-right font-medium">On hand</th>
              <th className="px-3 py-2 text-right font-medium">Available</th>
              <th className="px-3 py-2 text-right font-medium">Allocated holds</th>
              <th className="px-3 py-2 text-right font-medium">Hold %</th>
              <th className="px-3 py-2 text-right font-medium">Est. value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/50">
            {data.items.map((h, i) => (
              <tr key={`${h.sku}-${h.dc}-${i}`} className="hover:bg-muted/30">
                <td className="px-3 py-2 font-mono">{h.sku}</td>
                <td className="px-3 py-2">{h.dc}</td>
                <td className="px-3 py-2 text-right font-mono tabular-nums">
                  {fmtNum(h.on_hand)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">
                  {fmtNum(h.available)}
                </td>
                <td className="px-3 py-2 text-right font-mono tabular-nums text-amber-600 dark:text-amber-400">
                  {fmtNum(h.allocated_holds)}
                </td>
                <td className="px-3 py-2 text-right font-mono">{fmtPct(h.holds_pct)}</td>
                <td className="px-3 py-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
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
