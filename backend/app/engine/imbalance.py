"""Imbalance detection + ranked decision feed.

A SKU is "imbalanced" when one DC is rich (`days_of_supply >= 60`) while
another is starving (`days_of_supply < 10`). For every imbalance we
build a Decision: `TRANSFER from rich_dc -> hungry_dc, qty=...`, with
the cost model attached.

We also flag two adjacent decision types:
- REORDER: every DC below 14 days, no rich peer to transfer from.
- HOLD:    salesperson hold > 30 days unmoved (Hidden Inventory).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

import duckdb

from app.config import get_calibration, get_cost_model_config, get_settings
from app.engine.cost_model import evaluate_transfer_vs_wait
from app.engine.demand import demand_rate
from app.ingest.hygiene import (
    available_units,
    ceil_pallets,
    days_of_supply,
    enforce_moq,
    normalise_customer_key,
    round_to_case,
)
from app.ingest.schema_resolver import load_schema


@dataclass
class Decision:
    decision_id: str
    action: str
    severity: str
    sku: str
    sku_desc: str | None
    from_dc: str | None
    to_dc: str | None
    qty: float
    units_per_pallet: float | None
    pallets: int | None
    one_liner: str
    risk_score: float
    confidence: str
    days_of_supply_hot: float | None
    days_of_supply_cold: float | None
    daily_demand: float
    cost_breakdown: dict[str, Any]
    inputs: dict[str, Any] = field(default_factory=dict)


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def _confidence_tag(score: float) -> str:
    if score >= 0.9:
        return "high"
    if score >= 0.6:
        return "medium"
    return "low"


def _sku_master_row(con: duckdb.DuckDBPyConnection, sku: str) -> dict:
    r = con.execute(
        """
        SELECT sku_desc, case_pack, cases_per_pallet, lead_time_days, moq, shelf_life_mo
        FROM sku_master WHERE sku = ?
        """,
        [sku],
    ).fetchone()
    if not r:
        return {}
    return {
        "sku_desc": r[0],
        "case_pack": r[1],
        "cases_per_pallet": r[2],
        "lead_time_days": r[3],
        "moq": r[4],
        "shelf_life_mo": r[5],
    }


def risk_score(
    days_of_supply_low: float,
    daily_demand: float,
    orders_in_window: float,
    history_chargebacks: float,
    otif_gap: float,
) -> float:
    """Per-SKU risk score in [0, 1] using config weights.

    Each input is normalised to [0, 1] so weights stay interpretable:
        dos_term       = 1 - clamp(dos / 14, 0, 1)
        demand_term    = clamp(daily_demand / 100, 0, 1)
        orders_term    = clamp(orders_in_window / 5, 0, 1)
        history_term   = clamp(history_chargebacks / 5000, 0, 1)
        otif_term      = clamp((threshold - score) / 5, 0, 1)
    """
    cfg = get_cost_model_config()
    w = cfg.risk_score_weights

    def clamp(v, lo=0.0, hi=1.0):
        return max(lo, min(hi, v))

    dos_term = 1.0 - clamp(days_of_supply_low / 14.0)
    demand_term = clamp(daily_demand / 100.0)
    orders_term = clamp(orders_in_window / 5.0)
    history_term = clamp(history_chargebacks / 5000.0)
    otif_term = clamp(otif_gap / 5.0)

    score = (
        w["dos"] * dos_term
        + w["demand"] * demand_term
        + w["orders_in_window"] * orders_term
        + w["history"] * history_term
        + w["otif"] * otif_term
    )
    return round(min(1.0, max(0.0, score)), 4)


def _orders_in_window(con: duckdb.DuckDBPyConnection, sku: str, dc: str, days: int = 14) -> float:
    days = int(days)
    r = con.execute(
        f"""
        SELECT count(DISTINCT sop_number)
        FROM sales
        WHERE sku = ? AND dc = ?
          AND doc_date >= CURRENT_DATE - INTERVAL '{days}' DAY
          AND upper(sop_type) IN ('INVOICE', 'INVOICES', 'INV')
        """,
        [sku, dc],
    ).fetchone()
    return float((r or [0])[0] or 0)


def _top_customer_at_dc(
    con: duckdb.DuckDBPyConnection, sku: str, dc: str, days: int = 14
) -> str | None:
    """Customer with the largest recent revenue for (sku, dc).

    Used to attach a real customer's OTIF profile (revenue, score,
    threshold) to the wait-cost math instead of a generic placeholder.
    Returns None if no invoice lines exist in the window.
    """
    r = con.execute(
        f"""
        SELECT customer_id
        FROM sales
        WHERE sku = ? AND dc = ?
          AND customer_id IS NOT NULL
          AND doc_date >= CURRENT_DATE - INTERVAL '{days}' DAY
          AND upper(sop_type) IN ('INVOICE', 'INVOICES', 'INV')
        GROUP BY customer_id
        ORDER BY sum(coalesce(ext_price, 0)) DESC
        LIMIT 1
        """,
        [sku, dc],
    ).fetchone()
    return str(r[0]) if r and r[0] else None


def _history_chargebacks(con: duckdb.DuckDBPyConnection, sku_desc: str | None) -> float:
    """Operational chargebacks tied to this product family in the last year."""
    if not sku_desc:
        return 0.0
    r = con.execute(
        """
        SELECT coalesce(sum(amount), 0)
        FROM chargebacks
        WHERE sku_desc = ?
          AND doc_date >= CURRENT_DATE - INTERVAL '365' DAY
          AND upper(coalesce(cause_code, '')) NOT IN ('CRED03', 'CRED05', 'CRED06', 'CRED09')
        """,
        [sku_desc],
    ).fetchone()
    return float((r or [0])[0] or 0)


def detect_imbalances(
    as_of: date | None = None,
    severity_threshold: float | None = None,
    con: duckdb.DuckDBPyConnection | None = None,
) -> list[Decision]:
    """Find (sku, dc_pair) imbalances and build Decision rows."""
    schema = load_schema()
    cfg = get_cost_model_config()
    cal = get_calibration()
    own = con is None
    con = con or _connect()
    try:
        skus_dcs = con.execute(
            """
            SELECT sku, dc, on_hand, available
            FROM inventory_snapshot
            WHERE dc IN ('SF', 'NJ', 'LA')
              AND coalesce(on_hand, 0) >= 0
            """
        ).fetchall()
        by_sku: dict[str, dict[str, dict]] = {}
        for sku, dc, on_hand, avail in skus_dcs:
            by_sku.setdefault(sku, {})[dc] = {
                "on_hand": float(on_hand or 0),
                "available": float(avail or 0),
                "holds": max(0.0, float(on_hand or 0) - float(avail or 0)),
            }

        decisions: list[Decision] = []
        for sku, by_dc in by_sku.items():
            sm = _sku_master_row(con, sku)
            sku_desc = sm.get("sku_desc")
            cases_per_pallet = sm.get("cases_per_pallet")
            case_pack = sm.get("case_pack")
            moq = sm.get("moq")
            units_per_pallet = (cases_per_pallet or 0) * (case_pack or 1) if cases_per_pallet else None
            cb_history = _history_chargebacks(con, sku_desc)

            dc_states: list[dict] = []
            for dc in schema.ship_dcs:
                inv = by_dc.get(dc)
                if not inv:
                    continue
                dr = demand_rate(sku, dc=dc, window=90, channel_aware=True, con=con)
                avail = inv["available"]
                dos = days_of_supply(avail, dr.daily_units)
                dc_states.append(
                    {
                        "dc": dc,
                        "available": avail,
                        "daily_demand": dr.daily_units,
                        "dos": dos,
                        "method": dr.method,
                        "spike_multiplier": dr.spike_multiplier,
                    }
                )

            if not dc_states:
                continue

            total_demand = sum(s["daily_demand"] for s in dc_states)
            total_avail = sum(s["available"] for s in dc_states)
            if total_demand <= 0 or total_avail <= 0:
                continue
            company_dos = total_avail / max(total_demand, 0.0001)

            # Relative imbalance: a DC is hungry when its DOS is much
            # lower than the company average, while at least one peer is
            # comfortable. This handles the live snapshot, where most
            # SKUs are not in absolute crisis but allocation is uneven.
            hungry = [
                s for s in dc_states
                if s["dos"] is not None
                and s["daily_demand"] > 0
                and (s["dos"] < 14 or s["dos"] < company_dos * 0.4)
            ]
            rich = [
                s for s in dc_states
                if s["dos"] is not None
                and (s["dos"] >= 60 or s["dos"] >= company_dos * 1.6)
                and s["available"] >= 50
            ]

            for h in hungry:
                qualified_rich = [
                    r for r in rich
                    if r["dc"] != h["dc"] and r["available"] >= max(h["daily_demand"] * 7, 50)
                ]
                if qualified_rich:
                    qualified_rich.sort(key=lambda r: -r["dos"])
                    src = qualified_rich[0]
                    units_to_move = min(
                        max(h["daily_demand"] * 21, 100),
                        src["available"] * 0.5,
                    )
                    if case_pack:
                        units_to_move = round_to_case(units_to_move, case_pack)
                    units_to_move = enforce_moq(units_to_move, moq)
                    pallets = ceil_pallets(units_to_move, units_per_pallet) if units_per_pallet else None

                    orders_open = _orders_in_window(con, sku, h["dc"], days=14)
                    miss_prob = max(0.5, min(0.95, 1.0 - (h["dos"] or 0) / 14.0))

                    # Resolve a real customer for the wait-cost math:
                    # top recent invoice customer at this (sku, dc),
                    # looked up in the calibrated profile index. Falls
                    # back to the global-median profile the calibrator
                    # computed from all customers so the numbers still
                    # scale with PoP's real book of business.
                    top_cid = _top_customer_at_dc(con, sku, h["dc"], days=14)
                    profile = cal.profile_for(top_cid)
                    customer_score_pct = (
                        float(profile.get("otif_score", 0.92)) * 100.0
                    )
                    customer_threshold_pct = (
                        float(profile.get("otif_threshold", 0.95)) * 100.0
                    )
                    annual_customer_revenue = float(
                        profile.get("annual_revenue_usd", 500_000.0)
                    )

                    cb = evaluate_transfer_vs_wait(
                        units=units_to_move,
                        units_per_pallet=units_per_pallet,
                        from_dc=src["dc"],
                        to_dc=h["dc"],
                        cause_codes=["CRED02", "CRED15"],
                        customer=top_cid,
                        miss_probability=miss_prob,
                        customer_score=customer_score_pct,
                        customer_threshold=customer_threshold_pct,
                        annual_customer_revenue=annual_customer_revenue,
                        in_window_already=False,
                        con=con,
                    )

                    rs = risk_score(
                        days_of_supply_low=h["dos"] or 0,
                        daily_demand=h["daily_demand"],
                        orders_in_window=orders_open,
                        history_chargebacks=cb_history,
                        otif_gap=3.0,
                    )
                    if severity_threshold is not None and rs < severity_threshold:
                        continue
                    sev = "HIGH" if rs >= 0.7 else "MED" if rs >= 0.4 else "LOW"
                    decisions.append(
                        Decision(
                            decision_id=f"T-{sku}-{h['dc']}",
                            action="TRANSFER",
                            severity=sev,
                            sku=sku,
                            sku_desc=sku_desc,
                            from_dc=src["dc"],
                            to_dc=h["dc"],
                            qty=units_to_move,
                            units_per_pallet=units_per_pallet,
                            pallets=pallets,
                            one_liner=(
                                f"{src['dc']} has {src['dos']:.0f}d cover, "
                                f"{h['dc']} has {h['dos']:.1f}d - move {int(units_to_move)} units"
                            ),
                            risk_score=rs,
                            confidence=_confidence_tag(0.85),
                            days_of_supply_hot=src["dos"],
                            days_of_supply_cold=h["dos"],
                            daily_demand=h["daily_demand"],
                            cost_breakdown={
                                "transfer": cb.transfer_cost,
                                "wait": cb.wait_cost,
                                "savings": cb.savings,
                                "components": cb.components,
                                "inputs": cb.inputs,
                            },
                            inputs={
                                "company_dos": round(company_dos, 2),
                                "rich_dc": src,
                                "hungry_dc": h,
                                "history_chargebacks_usd": round(cb_history, 2),
                                "orders_in_window_14d": orders_open,
                                "miss_probability": miss_prob,
                                "config_weights": cfg.risk_score_weights,
                                "customer_profile": {
                                    "customer_id": top_cid,
                                    "source": "calibrated"
                                    if top_cid and top_cid in cal.customer_profiles
                                    else "global_median",
                                    "annual_revenue_usd": annual_customer_revenue,
                                    "otif_score_pct": round(customer_score_pct, 2),
                                    "otif_threshold_pct": round(
                                        customer_threshold_pct, 2
                                    ),
                                },
                            },
                        )
                    )
                else:
                    rs = risk_score(
                        days_of_supply_low=h["dos"] or 0,
                        daily_demand=h["daily_demand"],
                        orders_in_window=_orders_in_window(con, sku, h["dc"], days=14),
                        history_chargebacks=cb_history,
                        otif_gap=3.0,
                    )
                    if severity_threshold is not None and rs < severity_threshold:
                        continue
                    sev = "HIGH" if rs >= 0.7 else "MED" if rs >= 0.4 else "LOW"
                    qty = max(h["daily_demand"] * 30, sm.get("moq") or 100)
                    if case_pack:
                        qty = round_to_case(qty, case_pack)
                    decisions.append(
                        Decision(
                            decision_id=f"R-{sku}-{h['dc']}",
                            action="REORDER",
                            severity=sev,
                            sku=sku,
                            sku_desc=sku_desc,
                            from_dc=None,
                            to_dc=h["dc"],
                            qty=qty,
                            units_per_pallet=units_per_pallet,
                            pallets=ceil_pallets(qty, units_per_pallet) if units_per_pallet else None,
                            one_liner=(
                                f"{h['dc']} {h['dos']:.1f}d cover, no rich peer to transfer - "
                                f"draft PO for {int(qty)}"
                            ),
                            risk_score=rs,
                            confidence=_confidence_tag(0.78),
                            days_of_supply_hot=None,
                            days_of_supply_cold=h["dos"],
                            daily_demand=h["daily_demand"],
                            cost_breakdown={
                                "transfer": 0.0,
                                "wait": 0.0,
                                "savings": 0.0,
                                "components": {},
                                "inputs": {"reorder_qty": qty, "moq": moq, "lead_time_days": sm.get("lead_time_days")},
                            },
                            inputs={"hungry_dc": h, "company_dos": round(company_dos, 2)},
                        )
                    )

        decisions.sort(key=lambda d: -d.risk_score)
        return decisions
    finally:
        if own:
            con.close()
