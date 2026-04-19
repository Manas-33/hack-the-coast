"use client";

import * as React from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import {
  Inbox,
  Rewind as RewindIcon,
  Activity,
  Truck,
  Target,
  PauseCircle,
  Sparkles,
  Info,
  Menu,
} from "lucide-react";

const NAV = [
  { href: "/inbox", label: "Inbox", icon: Inbox },
  { href: "/rewind", label: "Rewind", icon: RewindIcon },
  { href: "/patterns", label: "Patterns", icon: Activity },
  { href: "/inbound", label: "Inbound", icon: Truck },
  { href: "/otif", label: "OTIF", icon: Target },
  { href: "/holds", label: "Holds", icon: PauseCircle },
  { href: "/ask", label: "Ask", icon: Sparkles },
  { href: "/limitations", label: "Limitations", icon: Info },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  // Drawer is open by default on desktop; we close it on mobile after mount.
  const [open, setOpen] = React.useState(true);
  const [isMobile, setIsMobile] = React.useState(false);

  // Track viewport to determine mobile behavior (overlay + default closed).
  React.useEffect(() => {
    const mq = window.matchMedia("(max-width: 767px)");
    const sync = () => setIsMobile(mq.matches);
    sync();
    if (mq.matches) setOpen(false);
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  // On mobile, auto-close drawer on route change.
  React.useEffect(() => {
    if (isMobile) setOpen(false);
  }, [path, isMobile]);

  // Lock body scroll when mobile drawer is open.
  React.useEffect(() => {
    if (typeof document === "undefined") return;
    const shouldLock = isMobile && open;
    document.body.style.overflow = shouldLock ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [open, isMobile]);

  return (
    <div className="relative flex min-h-screen">
      {/* Mobile backdrop */}
      <button
        type="button"
        aria-hidden={!(isMobile && open)}
        tabIndex={-1}
        onClick={() => setOpen(false)}
        className={cn(
          "fixed inset-0 z-30 bg-black/40 backdrop-blur-sm transition-opacity md:hidden",
          isMobile && open ? "opacity-100" : "pointer-events-none opacity-0"
        )}
      />

      {/* Sidebar / drawer */}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-border/60 bg-card/85 backdrop-blur-md transition-transform duration-200 ease-out",
          open ? "translate-x-0" : "-translate-x-full",
          isMobile && open ? "shadow-2xl" : ""
        )}
      >
        <div className="flex items-center gap-3 px-5 pt-5 pb-4">
          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setOpen(false)}
            className="shrink-0 rounded-md p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted/60 transition-colors"
          >
            <Menu className="h-[18px] w-[18px]" />
          </button>
          <Link href="/" className="flex items-center gap-2.5 min-w-0">
            <span
              aria-hidden
              className="relative inline-block h-7 w-7 shrink-0 rounded-md bg-gradient-to-br from-primary to-accent shadow-[0_0_0_1px_rgba(0,0,0,0.04)_inset,0_1px_2px_rgba(0,0,0,0.05)]"
            />
            <span className="min-w-0 truncate">
              <span className="block font-heading text-[15px] font-semibold leading-tight tracking-tight text-foreground">
                Flux
              </span>
              <span className="block text-[10.5px] leading-tight text-muted-foreground">
                Recommend &middot; Review &middot; Confirm
              </span>
            </span>
          </Link>
        </div>

        <div className="mx-5 h-px bg-border/50" />

        <nav className="flex-1 overflow-y-auto px-3 py-4">
          <div className="px-2 pb-2 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted-foreground/80">
            Workspace
          </div>
          <ul className="space-y-0.5">
            {NAV.map((n) => {
              const active =
                path === n.href || path.startsWith(`${n.href}/`);
              const Icon = n.icon;
              return (
                <li key={n.href}>
                  <Link
                    href={n.href}
                    className={cn(
                      "group relative flex items-center gap-3 rounded-md px-3 py-2 text-[13px] font-medium transition-colors",
                      active
                        ? "bg-primary/10 text-primary"
                        : "text-muted-foreground hover:text-foreground hover:bg-muted/50"
                    )}
                  >
                    {active && (
                      <span
                        aria-hidden
                        className="absolute left-0 top-1/2 h-5 w-0.5 -translate-y-1/2 rounded-r-full bg-gradient-to-b from-primary to-accent"
                      />
                    )}
                    <Icon
                      className={cn(
                        "h-4 w-4 shrink-0 transition-colors",
                        active
                          ? "text-primary"
                          : "text-muted-foreground group-hover:text-foreground"
                      )}
                    />
                    <span className="truncate">{n.label}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="mx-5 h-px bg-border/50" />

        <div className="flex items-center justify-between px-5 py-4">
          <span className="font-mono text-[11px] text-muted-foreground/80">
            v0.1.0
          </span>
          <ThemeToggle />
        </div>
      </aside>

      {/* Content column (shifts right when drawer is open on desktop) */}
      <div
        className={cn(
          "flex min-h-screen flex-1 flex-col transition-[padding] duration-200 ease-out",
          open ? "md:pl-64" : "md:pl-0"
        )}
      >
        {/* Slim topbar shown only when the drawer is closed. The drawer itself
            carries the hamburger + brand when it's open, so there's no need to
            duplicate them here. */}
        {!open && (
          <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-border/60 bg-background/75 px-4 py-3 backdrop-blur-md">
            <button
              type="button"
              aria-label="Open navigation"
              aria-expanded={false}
              onClick={() => setOpen(true)}
              className="rounded-md p-1.5 text-muted-foreground hover:text-foreground hover:bg-muted/60 transition-colors"
            >
              <Menu className="h-5 w-5" />
            </button>
            <Link
              href="/"
              className="flex items-center gap-2 font-heading text-sm font-semibold tracking-tight text-foreground"
            >
              <span
                aria-hidden
                className="inline-block h-5 w-5 rounded-md bg-gradient-to-br from-primary to-accent"
              />
              Flux
            </Link>
            <span className="hidden sm:inline text-[11px] text-muted-foreground">
              Recommend &middot; Review &middot; Confirm
            </span>
            <div className="ml-auto">
              <ThemeToggle />
            </div>
          </header>
        )}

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
    </div>
  );
}
