"use client";

import { useMemo, useState } from "react";
import useSWR from "swr";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { api, fmtNum, fmtPct, fmtUsd, type OtifResponse } from "@/lib/api";

const fetcher = <T,>(url: string) => api<T>(url);

export function OtifClient() {
  const [days, setDays] = useState(90);
  const url = useMemo(() => `/api/otif?days=${days}`, [days]);
  const { data } = useSWR<OtifResponse>(url, fetcher);

  if (!data) return <Skeleton className="h-72 w-full" />;

  const sorted = [...data.customers].sort((a, b) => a.gap_to_threshold - b.gap_to_threshold);

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between">
        <div>
          <div className="text-xs uppercase tracking-wider text-muted-foreground">
            On time, in full
          </div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Customer OTIF tracker
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Lookback: last {data.lookback_days} days · {sorted.length} customers
          </p>
        </div>
        <select
          value={days}
          onChange={(e) => setDays(Number(e.target.value))}
          className="rounded-md border border-border/60 bg-background px-2 py-1 font-mono text-[11px]"
        >
          <option value={30}>30d</option>
          <option value={90}>90d</option>
          <option value={180}>180d</option>
          <option value={365}>365d</option>
        </select>
      </header>

      <div className="rounded-lg border border-border/60 bg-card/30 overflow-hidden">
        <table className="w-full text-[12px]">
          <thead className="bg-muted/30 text-muted-foreground">
            <tr className="text-left">
              <th className="px-3 py-2">Customer</th>
              <th className="px-3 py-2 text-right">OTIF score</th>
              <th className="px-3 py-2 text-right">Threshold</th>
              <th className="px-3 py-2 text-right">Gap</th>
              <th className="px-3 py-2 text-right">On-time</th>
              <th className="px-3 py-2 text-right">Fill</th>
              <th className="px-3 py-2 text-right">Sample lines</th>
              <th className="px-3 py-2 text-right">
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="cursor-help underline decoration-dotted decoration-muted-foreground/50 underline-offset-2">
                        Operational $
                      </span>
                    }
                  />
                  <TooltipContent side="top" className="max-w-xs text-xs leading-snug">
                    Chargebacks from real OTIF-relevant cause codes:
                    shipping penalty, compliance penalty, post-audit,
                    freight allowance, short-dated, damages.
                  </TooltipContent>
                </Tooltip>
              </th>
              <th className="px-3 py-2 text-right">
                <Tooltip>
                  <TooltipTrigger
                    render={
                      <span className="cursor-help underline decoration-dotted decoration-muted-foreground/50 underline-offset-2">
                        Trade-promo $
                      </span>
                    }
                  />
                  <TooltipContent side="top" className="max-w-xs text-xs leading-snug">
                    Trade-promo / markdown / slotting / co-op fees.
                    Excluded from OTIF math because ops can&apos;t prevent
                    them, but shown here so the customer&apos;s total
                    commercial exposure is visible.
                  </TooltipContent>
                </Tooltip>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border/40">
            {sorted.map((c) => {
              const gap = c.gap_to_threshold;
              const tone =
                gap < 0
                  ? "text-red-400"
                  : gap < 0.02
                  ? "text-amber-400"
                  : "text-emerald-400";
              return (
                <tr key={c.customer_key} className="hover:bg-muted/20">
                  <td className="px-3 py-2 font-medium">
                    {c.customer_key}
                    {gap < 0 && (
                      <Badge variant="destructive" className="ml-2 text-[10px]">
                        below threshold
                      </Badge>
                    )}
                  </td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums">
                    {fmtPct(c.score)}
                  </td>
                  <td className="px-3 py-2 text-right font-mono tabular-nums text-muted-foreground">
                    {fmtPct(c.threshold)}
                  </td>
                  <td className={`px-3 py-2 text-right font-mono tabular-nums ${tone}`}>
                    {gap >= 0 ? "+" : ""}
                    {fmtPct(gap)}
                  </td>
                  <td className="px-3 py-2 text-right font-mono">{fmtPct(c.on_time_rate)}</td>
                  <td className="px-3 py-2 text-right font-mono">{fmtPct(c.fill_rate)}</td>
                  <td className="px-3 py-2 text-right font-mono">{fmtNum(c.sample_lines)}</td>
                  <td className="px-3 py-2 text-right font-mono">
                    {fmtUsd(c.last_chargeback_usd)}
                  </td>
                  <td className="px-3 py-2 text-right font-mono text-muted-foreground">
                    {c.tpr_exposure_usd > 0 ? fmtUsd(c.tpr_exposure_usd) : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
