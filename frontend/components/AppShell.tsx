"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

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
    <div className="flex min-h-screen flex-col">
      <header className="border-b border-border/70 bg-background/80 backdrop-blur sticky top-0 z-30">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-6 px-6 py-3">
          <div className="flex items-center gap-3">
            <Link href="/" className="font-semibold tracking-tight">
              PoP Fulfillment Copilot
            </Link>
            <span className="text-xs text-muted-foreground hidden md:inline">
              Recommend &middot; review &middot; confirm
            </span>
          </div>
          <nav className="flex items-center gap-1 text-sm">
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
                    "rounded-md px-3 py-1.5 transition",
                    active
                      ? "bg-primary/10 text-primary"
                      : "text-muted-foreground hover:text-foreground hover:bg-muted/40"
                  )}
                >
                  {n.label}
                </Link>
              );
            })}
          </nav>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl flex-1 px-6 py-8">{children}</main>
      <footer className="border-t border-border/70 px-6 py-4 text-xs text-muted-foreground">
        <div className="mx-auto flex max-w-7xl items-center justify-between">
          <span>
            On-prem ready: file-in / file-out via /inbox and /outbox. No cloud
            DB writes to PoP&apos;s ERP.
          </span>
          <span className="font-mono opacity-60">v0.1.0</span>
        </div>
      </footer>
    </div>
  );
}
