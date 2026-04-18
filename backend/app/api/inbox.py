"""GET /api/inbox - prioritised decision queue for today."""
from __future__ import annotations

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Query

from app.engine.backtest import run_backtest
from app.engine.holds import detect_hidden_inventory
from app.engine.imbalance import detect_imbalances
from app.engine.inbound import detect_reroutes


router = APIRouter()


@router.get("/inbox")
def get_inbox(
    as_of: str | None = Query(default=None, description="ISO date for replay mode"),
    severity: str | None = Query(default=None, description="HIGH | MED | LOW"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    decisions = detect_imbalances()
    pos, reroutes = detect_reroutes()
    holds_summary, _ = detect_hidden_inventory()

    sev_set = {severity.upper()} if severity else None

    inbox: list[dict] = []
    for d in decisions:
        if sev_set and d.severity not in sev_set:
            continue
        row = asdict(d)
        row["kind"] = "imbalance"
        inbox.append(row)

    for r in reroutes:
        inbox.append(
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
                "confidence": "medium",
                "po_number": r.po_number,
                "days_of_supply_hot": r.bound_dc_dos,
                "days_of_supply_cold": r.target_dc_dos,
                "cost_breakdown": {},
            }
        )

    inbox.sort(key=lambda r: -float(r.get("risk_score") or 0))
    inbox = inbox[:limit]

    try:
        bt = run_backtest(use_cache=True)
        prev_lift = bt.net_pnl_lift_usd
    except Exception:  # noqa: BLE001
        prev_lift = 0.0

    return {
        "as_of": as_of or date.today().isoformat(),
        "filter": severity,
        "kpis": {
            "preventable_lift_usd": prev_lift,
            "decisions_count": len(inbox),
            "urgent_count": sum(1 for d in inbox if d.get("severity") == "HIGH"),
            "estimated_minutes_to_clear": max(1, len(inbox) * 2),
            "hidden_inventory_value_usd": holds_summary.get("estimated_value_usd", 0),
            "hidden_inventory_skus": holds_summary.get("total_skus_with_holds", 0),
            "open_pos": len(pos),
            "reroutes_recommended": len(reroutes),
        },
        "decisions": inbox,
    }
