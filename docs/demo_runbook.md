# Demo Runbook — 9 Beats in 7 Minutes

This is the rehearsal script. Each beat has a target time, the screen
to be on, and the exact line to say. Total target: **6:45**, leaving
~15 s of buffer.

## Pre-flight (do once before the demo)

```bash
# from repo root
./start_all.sh                                   # boots backend :8001 + frontend :3001
cd backend && source .venv/bin/activate
python -m scripts.prewarm_demo                   # locks backtest config + warms cache
open http://127.0.0.1:3001                       # confirm Inbox loads with KPIs
```

Verify the Inbox header shows:
- "Agent: Vertex AI live" *or* "offline / cached" — both are fine, just
  acknowledge it during the demo.
- Preventable lift KPI matches `state/backtest_summary.json::net_pnl_lift_usd`.

If anything fails, kill all and re-run `./start_all.sh`. Logs in
`state/logs/`.

---

## The 9 beats

### Beat 1 — Hook (0:00 → 0:30)

**Screen:** `/limitations` (one-pager, three columns)

> "Prince of Peace loses about $700K a year to chargebacks they can't
> dispute. We built a Copilot that prevents the operational ones — short
> shipments, late deliveries, missed delivery windows. Here's exactly
> what it does, what it doesn't, and the $429K we'd have saved them in
> 2024."

### Beat 2 — Inbox tour (0:30 → 1:30)

**Screen:** `/` (Inbox)

> "This is the queue an ops lead opens at 8 AM. Decisions ranked by
> risk score. Each row is one action — a transfer, a reorder, a
> reroute, a hold to release. Severity dot, expected savings, risk
> score with weights, confidence tag. Built around a single keyboard
> shortcut: J K to navigate, A to approve."

Press **J** twice to scroll, hover the risk score badge to show the
weight breakdown tooltip.

### Beat 3 — Decision Drawer + agent trace (1:30 → 2:45)

**Screen:** Click the top decision row → drawer opens

> "Two-sentence recommendation. Then the numbers — transfer cost vs.
> wait cost, the engine inputs, the source/target DOS. Then the agent
> trace. The model called five tools to verify every number it just
> said. We never hand-wave a number."

Click into the **Agent trace** tab, expand one tool call to show the
JSON result. Then click **Approve [A]**.

> "Approval writes a row to `outbox/transfers_pending.xlsx`. PoP's ops
> team imports it into SalesPad like any other transfer. Zero
> integration."

### Beat 4 — Rewind / counterfactual (2:45 → 3:45)

**Screen:** `/rewind`

> "This is what 2024 looked like. 7,195 operational chargebacks. The
> green bars are what Copilot would have prevented; amber is what
> today's manual process catches. The delta is $429K of net lift after
> freight."

Click into a hero card to show:

> "Cause code, customer, DC, actual chargeback amount, what Copilot
> would have done, freight cost of doing it. Defensible counterfactual,
> not a vibe."

### Beat 5 — Patterns / heatmap (3:45 → 4:30)

**Screen:** `/patterns`

> "Now zoom out. Top causes, top customers, top SKUs, monthly trend,
> DC×cause heatmap. Notice CRED02 dominates and Walmart is the top
> customer of those — that's where the next 90 days of focus go. The
> filters strip TPRs and commercial credits so we're only looking at
> chargebacks ops can actually move."

### Beat 6 — Hidden inventory (4:30 → 5:00)

**Screen:** `/holds`

> "Salesperson holds. Stock that's allocated but not shipped — invisible
> to fulfilment ops today. We surface them with an estimated trapped
> value. Releasing one of these gives back available inventory without
> touching a single PO."

### Beat 7 — Inbound reroutes (5:00 → 5:30)

**Screen:** `/inbound`

> "POs already in transit. The engine flags ones that should land at a
> different DC because demand has shifted. One-click approve writes a
> reroute file the freight forwarder can pick up."

### Beat 8 — Ask Copilot anything (5:30 → 6:15)

**Screen:** `/ask`

Click the canned suggestion **"Top 10 SKUs by chargeback dollars last
quarter"**.

> "Two tiers. Tier 1 is curated tools — deterministic, auditable, the
> recommendation cites a tool result and a method. Tier 2 is an NL→SQL
> sandbox — read-only DuckDB, single SELECT, 200-row cap. The model
> emits SQL the user can audit before running. No black boxes."

Switch to the SQL tab, run the pre-filled query, then collapse the
schema brief.

### Beat 9 — Path to Monday (6:15 → 6:45)

**Screen:** `/limitations` (scroll to "Path to Monday" card) → optional
slide deck slide B

> "We don't want a contract for a system that hasn't proven itself. We
> want 30 days of read-only file access. We log every Copilot
> recommendation vs. the ops team's actual decision. If the savings
> hit $260K — 60% of our projection — we wire the writes. If they
> don't, we walk away at zero integration cost. Thank you."

Mic drop. Q&A.

---

## Common questions to rehearse

- **"Why not just use a SQL agent?"** → "We do, in Tier 2. But the
  recommendations come from Tier 1 curated tools because that's what
  we'd trust to write a row to outbox. The NL→SQL is for ad-hoc
  exploration."
- **"Why DuckDB?"** → "Single-file embedded analytical store. No DBA,
  no Postgres install. Ships in PoP's existing IT footprint."
- **"Why Vertex AI specifically?"** → "Service-account auth, fits PoP's
  existing GCP posture, gemini-3.1-pro-preview handles function calling
  reliably. We never call `genai.configure(api_key=...)` — keys aren't
  a thing here."
- **"What if Vertex is down during the demo?"** → "Every LLM response
  is cached on disk. The Inbox header shows live vs. cached. Demo runs
  exactly the same."
