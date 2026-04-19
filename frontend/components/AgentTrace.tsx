"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, Wrench } from "lucide-react";
import type { ToolStep } from "@/lib/api";

export function AgentTrace({ steps }: { steps: ToolStep[] }) {
  if (!steps || steps.length === 0) {
    return (
      <div className="text-xs text-muted-foreground italic">
        No tool calls recorded for this response.
      </div>
    );
  }
  return (
    <ol className="space-y-1.5 font-mono text-[12px] leading-tight">
      {steps.map((step, idx) => (
        <Step key={idx} idx={idx} step={step} />
      ))}
    </ol>
  );
}

function Step({ step, idx }: { step: ToolStep; idx: number }) {
  const [open, setOpen] = useState(false);
  return (
    <li className="rounded-md border border-border/40 bg-card/30 px-2 py-1.5">
      <button
        type="button"
        onClick={() => setOpen((s) => !s)}
        className="flex w-full items-start gap-2 text-left hover:bg-muted/30 rounded px-1 py-0.5"
      >
        <span className="text-muted-foreground">{idx + 1}.</span>
        {open ? (
          <ChevronDown className="h-3.5 w-3.5 mt-[2px] text-muted-foreground" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5 mt-[2px] text-muted-foreground" />
        )}
        <Wrench className="h-3.5 w-3.5 mt-[2px] text-emerald-600 dark:text-emerald-400" />
        <span className="font-semibold">{step.name}</span>
        <span className="text-muted-foreground">
          ({summariseArgs(step.args)})
        </span>
        <span className="ml-auto text-muted-foreground">{step.ms}ms</span>
      </button>
      {open && (
        <pre className="mt-1.5 max-h-72 overflow-auto rounded bg-background/60 p-2 text-[11px] text-muted-foreground whitespace-pre-wrap break-words">
          {JSON.stringify(step.result, null, 2)}
        </pre>
      )}
    </li>
  );
}

function summariseArgs(args: Record<string, unknown> | null | undefined) {
  if (!args) return "";
  const entries = Object.entries(args).filter(([, v]) => v !== undefined && v !== null);
  if (entries.length === 0) return "";
  return entries
    .slice(0, 4)
    .map(([k, v]) => `${k}=${typeof v === "string" ? `"${v}"` : v}`)
    .join(", ");
}
