import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

export function KpiBadge({
  label,
  value,
  hint,
  accent,
  sub,
}: {
  label: string;
  value: string;
  hint?: string;
  accent?: "green" | "amber" | "neutral";
  sub?: string;
}) {
  const color =
    accent === "green"
      ? "text-emerald-400"
      : accent === "amber"
      ? "text-amber-400"
      : "text-foreground";

  const Body = (
    <div className="rounded-lg border border-border/60 bg-card/40 px-4 py-3">
      <div className="text-[11px] uppercase tracking-wider text-muted-foreground">
        {label}
      </div>
      <div className={`mt-1 text-2xl font-semibold tabular-nums ${color}`}>
        {value}
      </div>
      {sub && (
        <div className="text-xs text-muted-foreground mt-0.5">{sub}</div>
      )}
    </div>
  );

  if (!hint) return Body;
  return (
    <Tooltip>
      <TooltipTrigger render={Body} />
      <TooltipContent side="bottom" className="max-w-xs text-xs leading-snug">
        {hint}
      </TooltipContent>
    </Tooltip>
  );
}
