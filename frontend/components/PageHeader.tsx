import * as React from "react";
import { cn } from "@/lib/utils";

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  align = "between",
  className,
}: {
  eyebrow?: React.ReactNode;
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  align?: "between" | "end";
  className?: string;
}) {
  return (
    <header
      className={cn(
        "flex flex-wrap items-end gap-4",
        align === "between" ? "justify-between" : "justify-end",
        className
      )}
    >
      <div className="min-w-0 max-w-3xl">
        {eyebrow && (
          <div className="text-[11px] font-medium uppercase tracking-[0.14em] text-muted-foreground">
            {eyebrow}
          </div>
        )}
        <h1 className="mt-1 font-heading text-[1.7rem] font-semibold leading-tight tracking-tight text-foreground">
          <span className="bg-gradient-to-r from-foreground to-foreground/70 bg-clip-text text-transparent">
            {title}
          </span>
        </h1>
        <div className="mt-2 h-px w-16 bg-gradient-to-r from-primary/60 via-accent/40 to-transparent" />
        {description && (
          <div className="mt-3 text-sm leading-relaxed text-muted-foreground">
            {description}
          </div>
        )}
      </div>
      {actions && (
        <div className="flex items-center gap-2">{actions}</div>
      )}
    </header>
  );
}
