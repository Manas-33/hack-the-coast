import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

export function RiskScoreBadge({
  score,
  weights,
}: {
  score?: number;
  weights?: Record<string, number>;
}) {
  const s = score ?? 0;
  const color =
    s >= 0.7
      ? "bg-red-500/10 text-red-700 border-red-500/30 dark:bg-red-500/15 dark:text-red-300"
      : s >= 0.4
      ? "bg-amber-500/10 text-amber-700 border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300"
      : "bg-emerald-500/10 text-emerald-700 border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-300";
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <span
            className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-mono ${color}`}
          >
            risk {s.toFixed(2)}
          </span>
        }
      />
      <TooltipContent side="bottom" className="max-w-xs text-xs leading-snug">
        <div className="font-medium">Risk score weights</div>
        <div className="font-mono mt-1">
          {weights ? (
            Object.entries(weights).map(([k, v]) => (
              <div key={k} className="flex justify-between gap-3">
                <span>{k}</span>
                <span>{v.toFixed(2)}</span>
              </div>
            ))
          ) : (
            <span>dos 0.35 + demand 0.20 + orders 0.15 + history 0.20 + otif 0.10</span>
          )}
        </div>
      </TooltipContent>
    </Tooltip>
  );
}
