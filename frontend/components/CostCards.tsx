import { fmtUsd } from "@/lib/api";

export function CostCards({
  transferCost,
  waitCost,
  savings,
}: {
  transferCost?: number;
  waitCost?: number;
  savings?: number;
}) {
  return (
    <div className="grid grid-cols-3 gap-3">
      <Card title="Transfer cost" value={fmtUsd(transferCost)} tone="neutral" />
      <Card title="Wait cost" value={fmtUsd(waitCost)} tone="amber" />
      <Card title="Net savings" value={fmtUsd(savings)} tone="green" />
    </div>
  );
}

function Card({ title, value, tone }: { title: string; value: string; tone: string }) {
  const cls =
    tone === "green"
      ? "border-emerald-500/30 bg-emerald-500/[0.06]"
      : tone === "amber"
      ? "border-amber-500/30 bg-amber-500/[0.06]"
      : "border-border/60 bg-card/60 dark:bg-card/40";
  const valCls =
    tone === "green"
      ? "text-emerald-600 dark:text-emerald-400"
      : tone === "amber"
      ? "text-amber-600 dark:text-amber-400"
      : "text-foreground";
  return (
    <div className={`rounded-lg border px-3 py-2.5 ${cls}`}>
      <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
        {title}
      </div>
      <div className={`mt-0.5 text-xl font-semibold tabular-nums ${valCls}`}>
        {value}
      </div>
    </div>
  );
}
