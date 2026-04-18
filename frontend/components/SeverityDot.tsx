export function SeverityDot({ severity }: { severity?: string }) {
  const color =
    severity === "HIGH"
      ? "bg-red-500"
      : severity === "MED"
      ? "bg-amber-500"
      : "bg-emerald-500";
  return <span className={`inline-block h-2 w-2 rounded-full ${color}`} aria-label={severity} />;
}
