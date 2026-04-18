"""Rewind / 2024 backtest endpoints."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from app.engine.backtest import run_backtest


router = APIRouter()


@router.get("/rewind")
def get_rewind(refresh: bool = False) -> dict:
    summary = run_backtest(use_cache=not refresh)
    s = asdict(summary)
    return {
        "aggregate": {
            "events_replayed": s["events_replayed"],
            "operational_chargebacks_total_usd": s["operational_chargebacks_total_usd"],
            "preventable_usd_copilot": s["preventable_usd_copilot"],
            "preventable_usd_manual": s["preventable_usd_manual"],
            "additional_freight_usd": s["additional_freight_usd"],
            "net_pnl_lift_usd": s["net_pnl_lift_usd"],
            "annual_chargeback_exposure_usd": s["annual_chargeback_exposure_usd"],
        },
        "by_cause_code": s["by_cause_code"],
        "hero_cards": s["hero_cards"],
        "config_hash": s["config_hash"],
        "ran_at": s["ran_at"],
    }


@router.post("/rewind/replay")
def replay(payload: dict) -> dict:
    """Return the Inbox as it would have looked on a historical date.

    For the demo this returns the (deterministic) backtest events for
    the requested doc_date. Re-running the live engine against historical
    inventory_history is the next step for prod, but the cached events
    already contain the engine's recommendation + freight cost + savings.
    """
    as_of = payload.get("as_of")
    summary = run_backtest(use_cache=True)
    s = asdict(summary)
    rows = [
        e for e in s["hero_cards"]
        if not as_of or e.get("doc_date", "").startswith(str(as_of))
    ]
    return {
        "as_of": as_of,
        "highlight": payload.get("highlight"),
        "decisions": rows,
        "config_hash": s["config_hash"],
    }
