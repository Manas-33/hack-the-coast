"""Domain hygiene helpers shared across the engine.

Per the project brief, salesperson holds make `available` differ from
`on_hand`. Treating `on_hand` as bookable is the single biggest cause of
stockouts in PoP's flow, so all engine code uses `available` and surfaces
hidden inventory separately.
"""
from __future__ import annotations

import math
from datetime import timedelta
from typing import Iterable

import duckdb

from app.config import get_cost_model_config


# ---------------------------------------------------------------------------
# Inventory hygiene
# ---------------------------------------------------------------------------


def available_units(on_hand: float | None, allocated_holds: float | None) -> float:
    """Return bookable units = on_hand - allocated_holds, floored at 0.

    The Inventory Snapshot already exposes `Available` and `On Hand`. We
    keep this helper for places that need the derivation (eg. reconstructed
    historical state, where we have on_hand but not the holds breakdown).
    """
    o = float(on_hand or 0.0)
    a = float(allocated_holds or 0.0)
    return max(0.0, o - a)


# ---------------------------------------------------------------------------
# Cause-code (TPR) filter
# ---------------------------------------------------------------------------


def is_tpr(cause_code: str | None, cause_desc: str | None = None) -> bool:
    """Return True for trade-promotion / markdown chargebacks.

    These are commercial concessions, not operational failures, and must
    be excluded from the preventable-$ headline.
    """
    cfg = get_cost_model_config()
    if not cause_code:
        code_match = False
    else:
        code_match = cause_code.strip().upper() in {c.upper() for c in cfg.tpr_cause_codes}
    desc_match = False
    if cause_desc:
        d = cause_desc.lower()
        desc_match = any(t in d for t in ["tpr", "scan down", "promo", "markdown", "co-op"])
    return code_match or desc_match


def chargebacks_operational_clause() -> str:
    """SQL fragment that filters out TPR rows.

    Use as: `... WHERE {chargebacks_operational_clause()}`.
    """
    cfg = get_cost_model_config()
    codes = ",".join(f"'{c.upper()}'" for c in cfg.tpr_cause_codes)
    return (
        f"(coalesce(upper(trim(cause_code)), '') NOT IN ({codes}) "
        "AND coalesce(lower(cause_desc), '') NOT LIKE '%tpr%' "
        "AND coalesce(lower(cause_desc), '') NOT LIKE '%scan down%' "
        "AND coalesce(lower(cause_desc), '') NOT LIKE '%co-op%' "
        "AND coalesce(lower(cause_desc), '') NOT LIKE '%markdown%' "
        "AND coalesce(lower(cause_desc), '') NOT LIKE '%promo%')"
    )


# ---------------------------------------------------------------------------
# Order-quantity rounding
# ---------------------------------------------------------------------------


def ceil_pallets(units: float, units_per_pallet: float | None) -> int:
    if not units_per_pallet or units_per_pallet <= 0:
        return 1
    return int(math.ceil(units / units_per_pallet))


def enforce_moq(qty: float, moq: float | None) -> float:
    if moq and qty < moq:
        return float(moq)
    return float(qty)


def round_to_case(qty: float, case_pack: float | None) -> float:
    """Round up to a whole case multiple."""
    if not case_pack or case_pack <= 0:
        return float(qty)
    return float(case_pack) * math.ceil(qty / case_pack)


# ---------------------------------------------------------------------------
# Lead-time z-score helper
# ---------------------------------------------------------------------------


def lead_time_p95(
    con: duckdb.DuckDBPyConnection, vendor_id: str | None, sku: str | None = None
) -> tuple[float, float, int]:
    """Return (mean, p95, n) of (receipt_date - po_date) days.

    Used to size the safety-stock buffer when reordering.
    """
    where = ["po_date IS NOT NULL", "receipt_date IS NOT NULL"]
    params: list[object] = []
    if vendor_id:
        where.append("vendor_id = ?")
        params.append(vendor_id)
    if sku:
        where.append("sku = ?")
        params.append(sku)
    sql = f"""
        SELECT
            avg(date_diff('day', po_date, receipt_date))                                AS mean_days,
            quantile_cont(date_diff('day', po_date, receipt_date), 0.95)                AS p95_days,
            count(*)                                                                    AS n
        FROM po_history
        WHERE {' AND '.join(where)}
    """
    r = con.execute(sql, params).fetchone()
    if not r:
        return (0.0, 0.0, 0)
    return (float(r[0] or 0.0), float(r[1] or 0.0), int(r[2] or 0))


def days_of_supply(available: float, daily_demand: float) -> float | None:
    if not daily_demand or daily_demand <= 0:
        return None
    return available / daily_demand


def date_window(end, lookback_days: int) -> tuple:
    return (end - timedelta(days=lookback_days), end)


def normalise_customer_key(name: str | None) -> str:
    """Pull the major-customer key (WALMART, COSTCO, ...) out of a customer name."""
    if not name:
        return ""
    s = name.upper()
    for token in ["WALMART", "WAL-MART", "COSTCO", "SPROUTS", "WHOLEFOODS",
                  "WHOLE FOODS", "KEHE", "UNFI", "TARGET", "KROGER"]:
        if token in s:
            return token.replace(" ", "").replace("-", "")
    return s.split()[0]
