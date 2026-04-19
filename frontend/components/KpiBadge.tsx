import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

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
      ? "text-emerald-600 dark:text-emerald-400"
      : accent === "amber"
      ? "text-amber-600 dark:text-amber-400"
      : "text-foreground";

  const topBar =
    accent === "green"
      ? "from-emerald-500/60 via-emerald-500/10 to-transparent"
      : accent === "amber"
      ? "from-amber-500/70 via-amber-500/10 to-transparent"
      : "from-primary/60 via-primary/10 to-transparent";

  const Body = (
    <div
      className={cn(
        "group relative overflow-hidden rounded-xl border border-border/60 bg-card/80 px-4 pt-4 pb-3.5 shadow-sm transition-all",
        "hover:shadow-md hover:border-border",
        "dark:bg-card/60 dark:hover:bg-card/80"
      )}
    >
      <span
        aria-hidden
        className={cn(
          "absolute inset-x-0 top-0 h-px bg-gradient-to-r",
          topBar
        )}
      />
      <div className="text-[10.5px] font-medium uppercase tracking-[0.12em] text-muted-foreground">
        {label}
      </div>
      <div
        className={cn(
          "mt-1.5 font-heading text-[1.65rem] font-semibold leading-none tabular-nums tracking-tight",
          color
        )}
      >
        {value}
      </div>
      {sub && (
        <div className="mt-1.5 text-[11.5px] leading-snug text-muted-foreground">
          {sub}
        </div>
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
