"""Phase 5 — pre-warm the LLM cache + lock the backtest config.

What this script does, in order:

1. Run `backend.app.engine.backtest.run_backtest(use_cache=False)` so the
   cached aggregate result on disk reflects today's `config.yaml`. This is
   the number the demo highlights in the Inbox header KPI; locking it
   means we don't get config drift between rehearsals.
2. Pull the top three engine decisions (highest risk, real numbers) and
   call `explain_decision(...)` on each. The first call hits Vertex (or
   the offline stub if the SA file is missing) and writes a JSON cache
   entry; every subsequent call returns instantly from disk so the
   Decision Drawer pops in <100 ms during the demo.
3. Pull the canned `/ask` questions from the API and call
   `answer_question(...)` for each. Same caching contract.
4. Print a compact summary of (a) the locked backtest dollars, (b) the
   3 hero decision IDs, (c) the 5 cached questions.

Run from repo root with:

    cd backend && source .venv/bin/activate && python -m scripts.prewarm_demo

It is safe to re-run; cache_put overwrites on each Vertex hit and reads
from disk on subsequent hits.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from app.agent.runner import answer_question, explain_decision, status as agent_status
from app.api.ask import get_suggestions
from app.config import get_settings
from app.engine.backtest import run_backtest
from app.engine.imbalance import detect_imbalances
from app.engine.inbound import detect_reroutes


def _hr(msg: str) -> None:
    print("\n" + "─" * 72)
    print(msg)
    print("─" * 72)


def lock_backtest() -> dict:
    _hr("Step 1/3 · Lock 2024 backtest aggregate")
    summary = run_backtest(use_cache=False)
    print(
        f"  events_replayed       = {summary.events_replayed:,}\n"
        f"  operational_cb_total  = ${summary.operational_chargebacks_total_usd:,.0f}\n"
        f"  preventable_copilot   = ${summary.preventable_usd_copilot:,.0f}\n"
        f"  preventable_manual    = ${summary.preventable_usd_manual:,.0f}\n"
        f"  additional_freight    = ${summary.additional_freight_usd:,.0f}\n"
        f"  net_pnl_lift          = ${summary.net_pnl_lift_usd:,.0f}\n"
        f"  config_hash           = {summary.config_hash}"
    )
    return {
        "config_hash": summary.config_hash,
        "net_pnl_lift_usd": summary.net_pnl_lift_usd,
    }


def _pick_hero_decisions(n: int = 3) -> list[dict]:
    """Top-N highest-risk decisions, mixed across imbalances and reroutes."""
    from dataclasses import asdict

    rows: list[dict] = []
    for d in detect_imbalances():
        row = asdict(d)
        row["kind"] = "imbalance"
        rows.append(row)
    _, reroutes = detect_reroutes()
    for r in reroutes[:5]:
        rows.append(
            {
                "kind": "reroute",
                "decision_id": f"PO-{r.po_number}-{r.to_dc}",
                "action": "REROUTE",
                "severity": "MED",
                "sku": r.sku,
                "from_dc": r.from_dc,
                "to_dc": r.to_dc,
                "qty": r.qty,
                "one_liner": r.one_liner,
                "risk_score": 0.55,
                "po_number": r.po_number,
                "cost_breakdown": {},
            }
        )
    rows.sort(key=lambda r: -float(r.get("risk_score") or 0))
    return rows[:n]


def prewarm_decisions() -> list[dict]:
    _hr("Step 2/3 · Pre-warm 3 hero Decision Drawer traces")
    heroes = _pick_hero_decisions(3)
    if not heroes:
        print("  (no live decisions to prewarm; engine returned empty)")
        return []
    cached: list[dict] = []
    for d in heroes:
        t0 = time.time()
        resp = explain_decision(d, force_refresh=True)
        ms = round((time.time() - t0) * 1000, 1)
        print(
            f"  · {d['decision_id']:<40} "
            f"action={d.get('action'):<10} "
            f"source={resp.source:<6} "
            f"tools={len(resp.tool_trace):>2}  ({ms} ms)"
        )
        cached.append({"decision_id": d["decision_id"], "source": resp.source})
    return cached


def prewarm_questions() -> list[dict]:
    _hr("Step 3/3 · Pre-warm canned /ask questions")
    suggestions = get_suggestions()["questions"]
    cached: list[dict] = []
    for q in suggestions:
        t0 = time.time()
        resp = answer_question(q, mode="auto")
        ms = round((time.time() - t0) * 1000, 1)
        # Force refresh by overwriting cache for canned questions
        # (use mode=auto so it goes through the same code path the UI uses).
        print(
            f"  · {q[:64]:<64} "
            f"source={resp.source:<6} "
            f"tools={len(resp.tool_trace):>2}  ({ms} ms)"
        )
        cached.append({"question": q, "source": resp.source})
    return cached


def main() -> None:
    print("PoP Fulfillment Copilot · Phase 5 prewarm")
    print(json.dumps(agent_status(), indent=2))
    locked = lock_backtest()
    decisions = prewarm_decisions()
    questions = prewarm_questions()

    s = get_settings()
    cache_dir = s.resolve(s.llm_cache_dir)
    cache_files = list(Path(cache_dir).glob("*.json")) if cache_dir.exists() else []
    print(
        f"\n[done] {len(cache_files)} cache entries on disk at {cache_dir}\n"
        f"       net_pnl_lift_usd={locked['net_pnl_lift_usd']:,.0f}\n"
        f"       hero decisions cached={len(decisions)}\n"
        f"       /ask questions cached={len(questions)}"
    )


if __name__ == "__main__":
    main()
