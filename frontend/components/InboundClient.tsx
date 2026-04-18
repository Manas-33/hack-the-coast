"use client";

import useSWR from "swr";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { toast } from "sonner";
import { Truck } from "lucide-react";
import { api, fmtNum, type InboundResponse, type Reroute } from "@/lib/api";

const fetcher = <T,>(url: string) => api<T>(url);

export function InboundClient() {
  const { data, mutate } = useSWR<InboundResponse>("/api/inbound", fetcher, {
    refreshInterval: 60_000,
  });

  if (!data) {
    return <Skeleton className="h-72 w-full" />;
  }

  async function approveReroute(r: Reroute) {
    try {
      const res = await api<{
        approved: boolean;
        outbox_file: string;
        outbox_row: number;
      }>(`/api/inbound/${r.po_number}/reroute`, {
        method: "POST",
        body: JSON.stringify({
          from_dc: r.from_dc,
          to_dc: r.to_dc,
          sku: r.sku,
          qty: r.qty,
          one_liner: r.one_liner,
        }),
      });
      toast.success(
        `Reroute approved · row ${res.outbox_row} -> ${res.outbox_file
          ?.split("/")
          .pop()}`
      );
      mutate();
    } catch (e) {
      toast.error(`Reroute failed: ${e}`);
    }
  }

  return (
    <div className="space-y-6">
      <header>
        <div className="text-xs uppercase tracking-wider text-muted-foreground">
          Inbound visibility
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">
          POs in flight & reroutes
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          {fmtNum(data.open_pos.length)} open POs ·{" "}
          {fmtNum(data.reroute_recommendations.length)} reroute recommendations.
        </p>
      </header>

      <section>
        <div className="mb-2 flex items-center gap-2 text-sm font-medium">
          <Truck className="h-4 w-4 text-emerald-400" />
          Reroute recommendations
        </div>
        <div className="rounded-lg border border-border/60 bg-card/30 overflow-hidden">
          <table className="w-full text-[12px]">
            <thead className="bg-muted/30 text-muted-foreground">
              <tr className="text-left">
                <th className="px-3 py-2">PO</th>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Qty</th>
                <th className="px-3 py-2">From → To</th>
                <th className="px-3 py-2">Bound DOS</th>
                <th className="px-3 py-2">Target DOS</th>
                <th className="px-3 py-2">Why</th>
                <th className="px-3 py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40">
              {data.reroute_recommendations.length === 0 ? (
                <tr>
                  <td colSpan={8} className="px-3 py-6 text-center text-muted-foreground">
                    No reroutes recommended right now.
                  </td>
                </tr>
              ) : (
                data.reroute_recommendations.map((r) => (
                  <tr key={`${r.po_number}-${r.to_dc}`} className="hover:bg-muted/20">
                    <td className="px-3 py-2 font-mono">{r.po_number}</td>
                    <td className="px-3 py-2 font-mono text-muted-foreground">{r.sku}</td>
                    <td className="px-3 py-2 tabular-nums">{fmtNum(r.qty)}</td>
                    <td className="px-3 py-2">
                      <Badge variant="outline" className="text-[10px]">
                        {r.from_dc} → {r.to_dc}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {r.bound_dc_dos != null ? `${r.bound_dc_dos.toFixed(1)}d` : "—"}
                    </td>
                    <td className="px-3 py-2 tabular-nums">
                      {r.target_dc_dos != null ? `${r.target_dc_dos.toFixed(1)}d` : "—"}
                    </td>
                    <td className="px-3 py-2 text-muted-foreground">{r.one_liner}</td>
                    <td className="px-3 py-2 text-right">
                      <Button
                        size="sm"
                        variant="outline"
                        className="h-7 text-[11px]"
                        onClick={() => approveReroute(r)}
                      >
                        Approve reroute
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section>
        <div className="mb-2 flex items-center gap-2 text-sm font-medium">
          Open purchase orders
        </div>
        <div className="rounded-lg border border-border/60 bg-card/30 overflow-hidden">
          <table className="w-full text-[12px]">
            <thead className="bg-muted/30 text-muted-foreground">
              <tr className="text-left">
                <th className="px-3 py-2">PO</th>
                <th className="px-3 py-2">SKU</th>
                <th className="px-3 py-2">Description</th>
                <th className="px-3 py-2">Qty</th>
                <th className="px-3 py-2">DC</th>
                <th className="px-3 py-2">Vendor</th>
                <th className="px-3 py-2">Promised ship</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/40">
              {data.open_pos.slice(0, 50).map((p) => (
                <tr key={`${p.po_number}-${p.sku}`} className="hover:bg-muted/20">
                  <td className="px-3 py-2 font-mono">{p.po_number}</td>
                  <td className="px-3 py-2 font-mono text-muted-foreground">{p.sku}</td>
                  <td className="px-3 py-2 max-w-xs truncate">{p.sku_desc ?? "—"}</td>
                  <td className="px-3 py-2 tabular-nums">{fmtNum(p.qty)}</td>
                  <td className="px-3 py-2">{p.bound_for_dc ?? "—"}</td>
                  <td className="px-3 py-2 text-muted-foreground">{p.vendor_id ?? "—"}</td>
                  <td className="px-3 py-2 font-mono text-[11px]">
                    {p.promised_ship ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.open_pos.length > 50 && (
            <div className="px-3 py-2 text-[11px] text-muted-foreground">
              showing 50 of {fmtNum(data.open_pos.length)}
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
