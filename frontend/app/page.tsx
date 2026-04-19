"use client";

import * as React from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { motion } from "framer-motion";
import { ArrowRight, Sparkles, ShieldCheck, LineChart } from "lucide-react";
import { ThemeToggle } from "@/components/ui/theme-toggle";

// Client-only dynamic import with no loading fallback, so the canvas is the
// only thing that ever fills this layer. Once mounted it stays mounted.
const Hero3D = dynamic(
  () => import("@/components/landing/Hero3D").then((m) => m.Hero3D),
  { ssr: false },
);

const FEATURES = [
  {
    icon: LineChart,
    title: "Proven on a full year of history",
    body:
      "Every recommendation replays against 2024 chargebacks with cause code weighting, so the preventable lift you see on screen is the lift you would actually have captured.",
  },
  {
    icon: Sparkles,
    title: "Never a black box",
    body:
      "Each answer ships with the full tool trace, the underlying SQL, and a written rationale. Your team can audit any decision in seconds.",
  },
  {
    icon: ShieldCheck,
    title: "Safe to roll out on Monday",
    body:
      "Everything stays on your side of the firewall. Recommendations land as Excel files in the outbox folder. No writes to SalesPad, no API work required.",
  },
];

const fadeUp = {
  hidden: { opacity: 0, y: 16 },
  show: (i: number = 0) => ({
    opacity: 1,
    y: 0,
    transition: { duration: 0.6, ease: [0.22, 1, 0.36, 1], delay: 0.08 * i },
  }),
};

export default function Landing() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-background text-foreground">
      {/* Persistent 3D canvas lives on the right half of the viewport. No
          backdrop-blur overlays sit on top of it, so it renders continuously
          without compositor interference. */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-y-0 right-0 z-0 w-full md:w-[62%] lg:w-[58%]"
      >
        <Hero3D className="h-full w-full" />
      </div>

      {/* Soft left-to-right wash only over the text column (fades out before it
          reaches the 3D area). Uses solid colors, never backdrop-filter. */}
      <div
        aria-hidden
        className="pointer-events-none fixed inset-y-0 left-0 z-[1] w-full bg-gradient-to-r from-background via-background to-transparent md:w-[70%] lg:w-[65%]"
      />
      {/* Subtle radial glow behind the 3D centre, for drama. */}
      <div
        aria-hidden
        className="pointer-events-none fixed right-0 top-1/2 z-[1] h-[60vh] w-[60vh] -translate-y-1/2 translate-x-1/4 rounded-full bg-[radial-gradient(closest-side,var(--primary)_0%,transparent_70%)] opacity-[0.12]"
      />

      {/* Top bar */}
      <header className="relative z-10 mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-5">
        <Link href="/" className="flex items-center gap-2.5">
          <span
            aria-hidden
            className="inline-block h-7 w-7 rounded-md bg-gradient-to-br from-primary to-accent shadow-[0_0_0_1px_rgba(0,0,0,0.04)_inset]"
          />
          <span className="font-heading text-[15px] font-semibold tracking-tight">
            Flux
          </span>
        </Link>
        <div className="flex items-center gap-4">
          <Link
            href="/limitations"
            className="hidden text-[12.5px] text-muted-foreground transition-colors hover:text-foreground sm:inline"
          >
            What it is, what it is not
          </Link>
          <ThemeToggle />
        </div>
      </header>

      {/* Hero content column (pinned to the left, leaves room for the 3D) */}
      <main className="relative z-10 mx-auto w-full max-w-7xl px-6 pb-16 pt-6 md:pt-14">
        <div className="md:max-w-xl lg:max-w-2xl">
          <motion.div
            initial="hidden"
            animate="show"
            variants={fadeUp}
            custom={0}
            className="mb-6 inline-flex items-center gap-2 rounded-full border border-border/60 bg-card/90 px-3 py-1 text-[11.5px] font-medium tracking-wide text-muted-foreground"
          >
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-primary opacity-70" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-primary" />
            </span>
            Running on the real 2024 PoP dataset
          </motion.div>

          <motion.h1
            initial="hidden"
            animate="show"
            variants={fadeUp}
            custom={1}
            className="font-heading text-[2.5rem] font-semibold leading-[1.05] tracking-tight sm:text-[3rem] md:text-[3.5rem] lg:text-[3.75rem]"
          >
            <span className="block bg-gradient-to-r from-foreground via-foreground to-foreground/75 bg-clip-text text-transparent">
              A digital ops manager
            </span>
            <span className="block bg-gradient-to-r from-primary via-primary to-accent bg-clip-text text-transparent">
              for Prince of Peace.
            </span>
          </motion.h1>

          <motion.p
            initial="hidden"
            animate="show"
            variants={fadeUp}
            custom={2}
            className="mt-6 max-w-xl text-[15.5px] leading-relaxed text-muted-foreground sm:text-base"
          >
            Flux reads every order, shipment, and inventory snapshot from your
            source systems each morning. It spots the store that is about to
            run out, the inbound container that is drifting late, and the
            chargeback waiting to hit the invoice. It drafts the fix. You
            review, you confirm, and your team ships the Excel.
          </motion.p>

          <motion.div
            initial="hidden"
            animate="show"
            variants={fadeUp}
            custom={3}
            className="mt-8 flex flex-wrap items-center gap-3"
          >
            <Link
              href="/inbox"
              className="group relative inline-flex items-center gap-2 overflow-hidden rounded-full bg-foreground px-6 py-3 text-[13.5px] font-semibold text-background shadow-lg shadow-primary/10 transition-all hover:shadow-primary/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <span
                aria-hidden
                className="absolute inset-0 -z-10 bg-gradient-to-r from-primary to-accent opacity-0 transition-opacity group-hover:opacity-100"
              />
              <span className="relative">Open the dashboard</span>
              <ArrowRight className="relative h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            </Link>
            <Link
              href="/ask"
              className="inline-flex items-center gap-2 rounded-full border border-border/70 bg-card/90 px-6 py-3 text-[13.5px] font-medium text-foreground transition-colors hover:bg-card"
            >
              <Sparkles className="h-4 w-4 text-primary" />
              Talk to Flux
            </Link>
          </motion.div>

          {/* Feature cards */}
          <motion.section
            initial="hidden"
            animate="show"
            variants={{
              hidden: {},
              show: {
                transition: { staggerChildren: 0.08, delayChildren: 0.3 },
              },
            }}
            className="mt-14 grid gap-3 sm:grid-cols-3"
          >
            {FEATURES.map((f) => {
              const Icon = f.icon;
              return (
                <motion.div
                  key={f.title}
                  variants={fadeUp}
                  className="group relative overflow-hidden rounded-2xl border border-border/60 bg-card/90 p-4 shadow-[0_8px_24px_-18px_rgba(0,0,0,0.2)] transition-all hover:-translate-y-0.5 hover:border-border hover:bg-card"
                >
                  <div
                    aria-hidden
                    className="pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-primary/60 to-transparent opacity-0 transition-opacity group-hover:opacity-100"
                  />
                  <div className="flex items-center gap-2 text-[12.5px] font-semibold text-foreground">
                    <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <Icon className="h-3.5 w-3.5" />
                    </span>
                    {f.title}
                  </div>
                  <p className="mt-2.5 text-[11.5px] leading-relaxed text-muted-foreground">
                    {f.body}
                  </p>
                </motion.div>
              );
            })}
          </motion.section>
        </div>
      </main>

      {/* Footer */}
      <footer className="relative z-10 mx-auto w-full max-w-7xl px-6 pb-8 text-[12px] text-muted-foreground">
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/50 pt-5">
          <span>
            Built for Hack the Coast 2026. Prompt 3, Inventory and Fulfillment.
          </span>
          <span className="font-mono opacity-70">v0.1.0</span>
        </div>
      </footer>
    </div>
  );
}
