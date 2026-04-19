"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";
import { GripVertical } from "lucide-react";
import {
  api,
  fmtNum,
  fmtUsd,
  type Decision,
  type DecisionResponse,
} from "@/lib/api";
import { AgentTrace } from "./AgentTrace";
import { Markdown } from "./Markdown";
import { RiskScoreBadge } from "./RiskScoreBadge";
import { SeverityDot } from "./SeverityDot";
import { CostCards } from "./CostCards";
import { NumbersView } from "./NumbersView";

const MIN_WIDTH = 420;
const MAX_WIDTH_VW = 0.95;
const DEFAULT_WIDTH = 720;
const STORAGE_KEY = "flux.decisionDrawer.width";

type Props = {
  decision: Decision | null;
  onClose: () => void;
};

export function DecisionDrawer({ decision, onClose }: Props) {
  const [resp, setResp] = useState<DecisionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState<"approve" | "reject" | null>(null);
  const [width, setWidth] = useState<number>(DEFAULT_WIDTH);
  const draggingRef = useRef(false);

  // Load persisted width on mount.
  useEffect(() => {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (raw) {
        const n = Number(raw);
        if (Number.isFinite(n) && n >= MIN_WIDTH) setWidth(n);
      }
    } catch {
      /* ignore */
    }
  }, []);

  // Drag-to-resize.
  useEffect(() => {
    function onMove(e: MouseEvent) {
      if (!draggingRef.current) return;
      e.preventDefault();
      const max = Math.max(MIN_WIDTH, window.innerWidth * MAX_WIDTH_VW);
      const next = Math.min(
        max,
        Math.max(MIN_WIDTH, window.innerWidth - e.clientX),
      );
      setWidth(next);
    }
    function onUp() {
      if (!draggingRef.current) return;
      draggingRef.current = false;
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      try {
        localStorage.setItem(STORAGE_KEY, String(Math.round(width)));
      } catch {
        /* ignore */
      }
    }
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [width]);

  const startDrag = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    draggingRef.current = true;
    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
  }, []);

  useEffect(() => {
    if (!decision) return;
    setResp(null);
    setLoading(true);
    api<DecisionResponse>(`/api/decision/${decision.decision_id}`)
      .then((r) => setResp(r))
      .catch((e) => toast.error(`Decision load failed: ${e}`))
      .finally(() => setLoading(false));
  }, [decision]);

  if (!decision) return null;
  const cb = decision.cost_breakdown ?? {};

  async function approve() {
    if (!decision) return;
    setSubmitting("approve");
    try {
      const r = await api<{ outbox_file: string; outbox_row: number }>(
        `/api/decision/${decision.decision_id}/approve`,
        { method: "POST", body: JSON.stringify({}) }
      );
      toast.success(
        `Approved · row ${r.outbox_row} appended to ${r.outbox_file?.split("/").pop()}`
      );
      onClose();
    } catch (e) {
      toast.error(`Approve failed: ${e}`);
    } finally {
      setSubmitting(null);
    }
  }

  async function reject() {
    if (!decision) return;
    setSubmitting("reject");
    try {
      await api(`/api/decision/${decision.decision_id}/reject`, {
        method: "POST",
        body: JSON.stringify({ reason: "rejected from UI" }),
      });
      toast(`Rejected ${decision.decision_id}`);
      onClose();
    } catch (e) {
      toast.error(`Reject failed: ${e}`);
    } finally {
      setSubmitting(null);
    }
  }

  return (
    <Sheet open={!!decision} onOpenChange={(o) => !o && onClose()}>
      <SheetContent
        side="right"
        className="!w-[var(--drawer-w)] !max-w-none flex flex-col gap-0 p-0"
        style={
          {
            ["--drawer-w" as string]: `${width}px`,
          } as React.CSSProperties
        }
      >
        {/* Resize handle on the left edge */}
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize decision drawer"
          onMouseDown={startDrag}
          onDoubleClick={() => setWidth(DEFAULT_WIDTH)}
          className="group absolute inset-y-0 left-0 z-30 flex w-2 cursor-col-resize items-center justify-center"
        >
          <span className="h-full w-px bg-border/60 transition-colors group-hover:bg-primary/60" />
          <span className="absolute left-0 top-1/2 -translate-y-1/2 rounded-r-md border border-l-0 border-border/60 bg-card/80 px-0.5 py-1 opacity-0 shadow-sm transition-opacity group-hover:opacity-100">
            <GripVertical className="h-3.5 w-3.5 text-muted-foreground" />
          </span>
        </div>

        <AnimatePresence>
          <motion.div
            key={decision.decision_id}
            initial={{ x: 24, opacity: 0 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: 24, opacity: 0 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
            className="flex h-full flex-col"
          >
            <SheetHeader className="border-b border-border/60 px-6 py-4">
              <div className="flex items-center gap-3">
                <SeverityDot severity={decision.severity} />
                <SheetTitle className="text-base">
                  {decision.action} &middot; {decision.sku}
                </SheetTitle>
                <Badge variant="secondary" className="text-[10px]">
                  {decision.kind}
                </Badge>
                <RiskScoreBadge
                  score={decision.risk_score}
                  weights={
                    (decision.inputs?.config_weights as Record<string, number>) ??
                    undefined
                  }
                />
                <Badge variant="outline" className="ml-auto text-[10px]">
                  {decision.confidence ?? "medium"} confidence
                </Badge>
              </div>
              <p className="text-sm text-muted-foreground mt-2">
                {decision.one_liner}
              </p>
            </SheetHeader>

            <div className="flex-1 overflow-y-auto px-6 py-5">
              <Tabs defaultValue="summary" className="space-y-4">
                <TabsList>
                  <TabsTrigger value="summary">Recommendation</TabsTrigger>
                  <TabsTrigger value="numbers">Numbers</TabsTrigger>
                  <TabsTrigger value="trace">
                    Agent trace{" "}
                    {resp?.agent.tool_trace?.length
                      ? `(${resp.agent.tool_trace.length})`
                      : ""}
                  </TabsTrigger>
                </TabsList>

                <TabsContent value="summary" className="space-y-4">
                  {loading || !resp ? (
                    <Skeleton className="h-32 w-full" />
                  ) : (
                    <div className="space-y-4">
                      <div className="rounded-xl border border-border/60 bg-card/60 p-4 shadow-sm dark:bg-card/40">
                        {resp.agent.recommendation && (
                          <Markdown className="text-[15px] font-semibold leading-snug [&_p]:mb-0 [&_p]:text-foreground [&_p]:font-semibold">
                            {resp.agent.recommendation}
                          </Markdown>
                        )}
                        {resp.agent.rationale && (
                          <div className="mt-2">
                            <Markdown className="text-sm text-foreground/85">
                              {resp.agent.rationale}
                            </Markdown>
                          </div>
                        )}
                        <div className="mt-3 flex items-center gap-2 text-[11px] text-muted-foreground">
                          <Badge variant="outline" className="text-[10px]">
                            {resp.agent.source}
                          </Badge>
                          <span className="font-mono">{resp.agent.model}</span>
                        </div>
                      </div>

                      <CostCards
                        transferCost={cb.transfer ?? cb.components?.transfer as number | undefined}
                        waitCost={cb.wait}
                        savings={cb.savings}
                      />

                      <div className="grid grid-cols-3 gap-3 text-sm">
                        <KV label="From DC" value={decision.from_dc ?? "—"} />
                        <KV label="To DC" value={decision.to_dc ?? "—"} />
                        <KV label="Qty" value={fmtNum(decision.qty)} />
                        <KV
                          label="Source DOS"
                          value={
                            decision.days_of_supply_hot != null
                              ? `${decision.days_of_supply_hot.toFixed(1)}d`
                              : "—"
                          }
                        />
                        <KV
                          label="Target DOS"
                          value={
                            decision.days_of_supply_cold != null
                              ? `${decision.days_of_supply_cold.toFixed(1)}d`
                              : "—"
                          }
                        />
                        <KV
                          label="Daily demand"
                          value={
                            decision.daily_demand != null
                              ? `${decision.daily_demand.toFixed(1)} u/d`
                              : "—"
                          }
                        />
                      </div>
                    </div>
                  )}
                </TabsContent>

                <TabsContent value="numbers" className="space-y-3">
                  <NumbersView
                    costBreakdown={cb as Record<string, unknown>}
                    inputs={decision.inputs ?? null}
                  />
                </TabsContent>

                <TabsContent value="trace">
                  {loading || !resp ? (
                    <Skeleton className="h-40 w-full" />
                  ) : (
                    <AgentTrace steps={resp.agent.tool_trace} />
                  )}
                </TabsContent>
              </Tabs>
            </div>

            <div className="border-t border-border/60 px-6 py-3 flex items-center gap-3">
              <Button
                size="sm"
                onClick={approve}
                disabled={!!submitting}
                className="bg-emerald-600 hover:bg-emerald-500"
              >
                {submitting === "approve" ? "Approving..." : "Approve [A]"}
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={reject}
                disabled={!!submitting}
              >
                {submitting === "reject" ? "Rejecting..." : "Reject [R]"}
              </Button>
              <span className="ml-auto text-xs text-muted-foreground">
                Expected savings:{" "}
                <span className="font-mono text-emerald-600 dark:text-emerald-400">
                  {fmtUsd(cb.savings)}
                </span>
              </span>
            </div>
          </motion.div>
        </AnimatePresence>
      </SheetContent>
    </Sheet>
  );
}

function KV({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-md border border-border/40 px-3 py-2 bg-card/30">
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">
        {label}
      </div>
      <div className="text-sm font-medium tabular-nums">{value}</div>
    </div>
  );
}

