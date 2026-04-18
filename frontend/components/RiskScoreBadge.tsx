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
    s >= 0.7 ? "bg-red-500/15 text-red-400 border-red-500/30"
    : s >= 0.4 ? "bg-amber-500/15 text-amber-400 border-amber-500/30"
    : "bg-emerald-500/15 text-emerald-400 border-emerald-500/30";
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
