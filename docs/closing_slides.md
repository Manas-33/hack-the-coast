# Closing Slides — PoP Fulfillment Copilot

These two slides ship at the end of the demo. Speaker notes are inline.
The numbers track `state/backtest_summary.json` and update automatically
when `python -m scripts.prewarm_demo` is re-run.

---

## Slide A — Rubric Checklist

> **Lower-third:** *PoP Fulfillment Copilot — built for HTC2026 Prompt 3*

| Judge rubric criterion                                   | How we hit it                                                                                                                                              |
| -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Solves the stated problem (inventory fulfillment)**    | Decision queue produces ranked transfers, reorders, reroutes, and hidden-inventory unlocks every refresh, against the full 11-file PoP dataset.            |
| **Quantifiable financial impact**                        | $429K net P&L lift on a 2024 backtest of 7,195 operational chargebacks; cause-code-weighted, not vibes.                                                    |
| **Real, defensible numbers**                             | Cost model uses real freight rates, OTIF thresholds, and chargeback amounts. Every recommendation has a tool trace you can click into.                     |
| **Honest about constraints**                             | `/limitations` page lists exactly what is in scope vs. cut. No fake API integrations.                                                                      |
| **Production-feasible on PoP's stack**                   | File-in (`/inbox`) → DuckDB → file-out (`/outbox`). Zero writes to PoP's on-prem ERP. Compatible with SalesPad / Microsoft Dynamics GP import workflow.    |
| **Strong UX / judge appeal**                             | Inbox + Decision Drawer + Rewind + Patterns + Inbound + OTIF + Holds + Ask + Limitations. Keyboard-driven (J/K/A/R), Recharts visualisations, clean dark theme. |
| **Differentiation from a generic agent**                 | Tier-1 curated tools (deterministic) + Tier-2 NL→SQL (sandboxed). Historical counterfactuals (Rewind). LLM extraction over Remarks for FDA/customs holds. |
| **Risk / safety**                                        | Service-account auth (no API keys). Read-only SQL sandbox. Cached LLM responses for offline-safe demo. Every approval writes a row to a reviewable Excel file. |

**Speaker beat (15 s):** “Every box on the rubric maps to a screen and a number you can click. We optimised for ‘defensible’ over ‘flashy’.”

---

## Slide B — Path to Monday

> **Lower-third:** *What ships first if PoP picks us*

```
Week 1
  ◯  Drop /inbox + /outbox into PoP's existing SMB share. Zero ERP writes.
  ◯  Run nightly ingest → DuckDB. Daily brief Excel auto-emails to ops lead.

Week 2–3
  ◯  Calibrate cause-code preventability against 2025 disputes.
  ◯  Train extractors on PoP's actual Remarks vocabulary (FDA, customs, returns).

Week 4–6
  ◯  Pilot with one DC + one customer (Walmart or Costco).
  ◯  30-day shadow: log every Copilot recommendation vs. ops decision on paper.

Month 2 (only if backtest holds, ≥60% of projected lift)
  ◯  Wire /outbox files into SalesPad transfer/PO creation as a one-click import.
  ◯  Promote to all 3 DCs and top 10 chargeback customers.
```

**The deal we're proposing today:** PoP gives us 90 days of read-only file
access. We give back a measured $X of avoided chargebacks (X reported
weekly on this dashboard). If the number is real, we wire the writes. If
it isn't, we walk away — at zero integration cost to PoP.

**Speaker beat (15 s):** “We don't want a contract for a system that
hasn't proven itself. We want 30 days to prove it on your data.”

---

### Demo close (final 10 seconds)

> "$429K of preventable chargebacks per year. Three DCs. Eleven files. One queue.
> Built end-to-end this weekend. Thank you."
