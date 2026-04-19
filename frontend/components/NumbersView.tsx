"use client";

import * as React from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip as ReTooltip,
  XAxis,
  YAxis,
} from "recharts";
import { fmtNum, fmtPct, fmtUsd } from "@/lib/api";
import { cn } from "@/lib/utils";

type Scalar = number | string | boolean | null | undefined;

// Normalise labels: snake_case -> Title Case
function label(key: string): string {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase())
    .trim();
}

function looksLikeMoney(key: string): boolean {
  return /_?(usd|cost|savings|lift|revenue|exposure|price|amount|freight|value)$/i.test(
    key,
  );
}

function looksLikePercent(key: string): boolean {
  return /_?(pct|percent|ratio|rate|share|weight)s?$/i.test(key);
}

function formatScalar(key: string, v: Scalar): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "string") return v;
  if (typeof v === "number") {
    if (!Number.isFinite(v)) return "—";
    if (looksLikeMoney(key)) return fmtUsd(v);
    if (looksLikePercent(key)) {
      // If it's already a fraction (|v| <= 1.5) show as percent, else treat as already percent number
      return Math.abs(v) <= 1.5 ? fmtPct(v) : `${v.toFixed(1)}%`;
    }
    // Integer-ish
    if (Math.abs(v - Math.round(v)) < 1e-9 && Math.abs(v) >= 10)
      return fmtNum(v);
    if (Math.abs(v) < 10) return v.toFixed(2);
    return fmtNum(v);
  }
  return String(v);
}

function isFlatNumberRecord(
  obj: Record<string, unknown>,
): obj is Record<string, number> {
  const vs = Object.values(obj);
  if (vs.length === 0) return false;
  return vs.every((v) => typeof v === "number" && Number.isFinite(v));
}

/**
 * Small horizontal bar chart for a flat { label: number } record.
 * Formats values based on key semantics (usd / pct / count).
 */
export function RecordBarChart({
  obj,
  parentKey = "",
  accent = "var(--chart-3)",
  positiveAccent = "var(--chart-3)",
  negativeAccent = "var(--chart-5)",
}: {
  obj: Record<string, number>;
  parentKey?: string;
  accent?: string;
  positiveAccent?: string;
  negativeAccent?: string;
}) {
  const rows = Object.entries(obj)
    .map(([k, v]) => ({
      key: k,
      label: label(k),
      value: v,
      display: formatScalar(parentKey || k, v),
    }))
    .sort((a, b) => Math.abs(b.value) - Math.abs(a.value));

  const height = Math.max(120, rows.length * 36 + 20);

  return (
    <div style={{ height }} className="w-full">
      <ResponsiveContainer>
        <BarChart
          data={rows}
          layout="vertical"
          margin={{ top: 4, right: 70, bottom: 4, left: 8 }}
          barCategoryGap={8}
        >
          <CartesianGrid
            horizontal={false}
            strokeDasharray="2 4"
            stroke="var(--border)"
            strokeOpacity={0.5}
          />
          <XAxis
            type="number"
            tickFormatter={(v) =>
              formatScalar(parentKey, Number(v)).replace(/\s.*$/, "")
            }
            stroke="var(--muted-foreground)"
            tick={{ fontSize: 10, fill: "var(--muted-foreground)" }}
            axisLine={false}
            tickLine={false}
          />
          <YAxis
            dataKey="label"
            type="category"
            width={150}
            stroke="var(--muted-foreground)"
            tick={{ fontSize: 11, fill: "var(--foreground)" }}
            axisLine={false}
            tickLine={false}
          />
          <ReTooltip
            cursor={{ fill: "var(--muted)", opacity: 0.35 }}
            contentStyle={{
              background: "var(--popover)",
              color: "var(--popover-foreground)",
              border: "1px solid var(--border)",
              borderRadius: 8,
              fontSize: 12,
              padding: "6px 10px",
            }}
            formatter={(v: number) => formatScalar(parentKey, v)}
          />
          <Bar dataKey="value" radius={[0, 6, 6, 0]} fill={accent}>
            {rows.map((r, i) => (
              <Cell
                key={i}
                fill={r.value < 0 ? negativeAccent : positiveAccent}
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function KVCell({
  label: l,
  value,
  strong,
}: {
  label: string;
  value: string;
  strong?: boolean;
}) {
  return (
    <div className="rounded-lg border border-border/50 bg-card/50 p-3">
      <div className="text-[10px] uppercase tracking-wider text-muted-foreground">
        {l}
      </div>
      <div
        className={cn(
          "mt-1 tabular-nums",
          strong
            ? "text-[15px] font-semibold text-foreground"
            : "text-sm font-medium text-foreground/90",
        )}
      >
        {value}
      </div>
    </div>
  );
}

function ScalarGrid({
  entries,
  parentKey = "",
}: {
  entries: [string, Scalar][];
  parentKey?: string;
}) {
  if (entries.length === 0) return null;
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
      {entries.map(([k, v]) => {
        const strong = typeof v === "number" && looksLikeMoney(parentKey || k);
        return (
          <KVCell
            key={k}
            label={label(k)}
            value={formatScalar(parentKey || k, v)}
            strong={strong}
          />
        );
      })}
    </div>
  );
}

function Section({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-2">
      <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted-foreground">
        {title}
      </div>
      {children}
    </div>
  );
}

function isScalar(v: unknown): v is Scalar {
  return (
    v === null ||
    v === undefined ||
    typeof v === "string" ||
    typeof v === "number" ||
    typeof v === "boolean"
  );
}

export function ObjectVisualizer({
  obj,
  parentKey = "",
}: {
  obj: unknown;
  parentKey?: string;
}) {
  if (obj === null || obj === undefined) {
    return (
      <div className="text-xs italic text-muted-foreground">No data.</div>
    );
  }
  if (isScalar(obj)) {
    return (
      <KVCell
        label={label(parentKey || "value")}
        value={formatScalar(parentKey, obj)}
      />
    );
  }
  if (Array.isArray(obj)) {
    // Array of scalars -> bar chart with numeric indices
    if (obj.every((x) => typeof x === "number" && Number.isFinite(x))) {
      const rec = Object.fromEntries(obj.map((v, i) => [`#${i + 1}`, v as number]));
      return <RecordBarChart obj={rec} parentKey={parentKey} />;
    }
    // Array of objects -> render each as a subsection
    return (
      <div className="space-y-3">
        {obj.map((item, i) => (
          <div
            key={i}
            className="rounded-lg border border-border/40 bg-background/30 p-3"
          >
            <div className="mb-2 text-[11px] font-mono text-muted-foreground">
              [{i}]
            </div>
            <ObjectVisualizer obj={item} parentKey={parentKey} />
          </div>
        ))}
      </div>
    );
  }
  if (typeof obj === "object") {
    const entries = Object.entries(obj as Record<string, unknown>);
    if (entries.length === 0) {
      return (
        <div className="text-xs italic text-muted-foreground">No fields.</div>
      );
    }

    const scalars: [string, Scalar][] = [];
    const numberRecords: [string, Record<string, number>][] = [];
    const nested: [string, unknown][] = [];

    for (const [k, v] of entries) {
      if (isScalar(v)) {
        scalars.push([k, v]);
      } else if (
        v &&
        typeof v === "object" &&
        !Array.isArray(v) &&
        isFlatNumberRecord(v as Record<string, unknown>)
      ) {
        numberRecords.push([k, v as Record<string, number>]);
      } else {
        nested.push([k, v]);
      }
    }

    return (
      <div className="space-y-4">
        {scalars.length > 0 && (
          <ScalarGrid entries={scalars} parentKey={parentKey} />
        )}
        {numberRecords.map(([k, rec]) => (
          <Section key={k} title={label(k)}>
            <div className="rounded-lg border border-border/50 bg-card/40 p-3">
              <RecordBarChart obj={rec} parentKey={k} />
            </div>
          </Section>
        ))}
        {nested.map(([k, v]) => (
          <Section key={k} title={label(k)}>
            <ObjectVisualizer obj={v} parentKey={k} />
          </Section>
        ))}
      </div>
    );
  }
  return null;
}

/**
 * Top-level "Numbers" view that renders a cost breakdown + engine inputs with
 * meaningful visualisations instead of a raw JSON dump.
 */
export function NumbersView({
  costBreakdown,
  inputs,
}: {
  costBreakdown?: Record<string, unknown> | null;
  inputs?: Record<string, unknown> | null;
}) {
  const hasCost = costBreakdown && Object.keys(costBreakdown).length > 0;
  const hasInputs = inputs && Object.keys(inputs).length > 0;

  // Pull summary numbers out of cost breakdown for a hero comparison chart.
  const summary: Record<string, number> = {};
  if (hasCost) {
    for (const k of ["transfer", "wait", "savings", "freight"] as const) {
      const v = (costBreakdown as Record<string, unknown>)[k];
      if (typeof v === "number" && Number.isFinite(v)) summary[k] = v;
    }
  }

  return (
    <div className="space-y-6">
      {Object.keys(summary).length >= 2 && (
        <Section title="Cost vs. Savings">
          <div className="rounded-xl border border-border/60 bg-card/40 p-3">
            <RecordBarChart obj={summary} parentKey="usd" />
          </div>
        </Section>
      )}

      {hasCost && (
        <Section title="Cost breakdown">
          <ObjectVisualizer obj={costBreakdown} />
        </Section>
      )}

      {hasInputs && (
        <Section title="Engine inputs">
          <ObjectVisualizer obj={inputs} />
        </Section>
      )}

      {!hasCost && !hasInputs && (
        <div className="text-sm italic text-muted-foreground">
          No engine numbers attached to this decision.
        </div>
      )}
    </div>
  );
}
