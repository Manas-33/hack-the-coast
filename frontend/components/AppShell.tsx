"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/ui/theme-toggle";

const NAV = [
  { href: "/", label: "Inbox" },
  { href: "/rewind", label: "Rewind" },
  { href: "/patterns", label: "Patterns" },
  { href: "/inbound", label: "Inbound" },
  { href: "/otif", label: "OTIF" },
  { href: "/holds", label: "Holds" },
  { href: "/ask", label: "Ask" },
  { href: "/limitations", label: "Limitations" },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  return (
    <div className="relative flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-border/60 bg-background/70 backdrop-blur-md supports-[backdrop-filter]:bg-background/55">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-6 px-6 py-3">
          <div className="flex items-center gap-3 min-w-0">
            <Link
              href="/"
              className="flex items-center gap-2 font-heading text-[15px] font-semibold tracking-tight text-foreground"
            >
              <span
                aria-hidden
                className="inline-block h-5 w-5 rounded-md bg-gradient-to-br from-primary to-accent shadow-[0_0_0_1px_rgba(0,0,0,0.04)_inset]"
              />
              PoP Fulfillment Copilot
            </Link>
            <span className="hidden md:inline text-xs text-muted-foreground">
              Recommend &middot; review &middot; confirm
            </span>
          </div>

          <div className="flex items-center gap-2">
            <nav className="flex items-center gap-0.5 text-sm">
              {NAV.map((n) => {
                const active =
                  n.href === "/"
                    ? path === "/"
                    : path === n.href || path.startsWith(`${n.href}/`);
                return (
                  <Link
                    key={n.href}
                    href={n.href}
                    className={cn(
                      "relative rounded-md px-2.5 py-1.5 text-[13px] font-medium transition-colors",
                      active
                        ? "text-primary"
                        : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                    )}
                  >
                    {n.label}
                    {active && (
                      <span
                        aria-hidden
                        className="absolute inset-x-2 -bottom-[13px] h-0.5 rounded-full bg-gradient-to-r from-primary to-accent"
                      />
                    )}
                  </Link>
                );
              })}
            </nav>
            <div className="mx-1 h-5 w-px bg-border/70" aria-hidden />
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-8">
        {children}
      </main>

      <footer className="border-t border-border/60 px-6 py-5 text-xs text-muted-foreground">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-2">
          <span>
            On-prem ready: file-in / file-out via /inbox and /outbox. No cloud
            DB writes to PoP&apos;s ERP.
          </span>
          <span className="font-mono opacity-70">v0.1.0</span>
        </div>
      </footer>
    </div>
  );
}
