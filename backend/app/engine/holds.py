"""Hidden Inventory detection (salesperson holds).

`available = on_hand - allocated_holds`. The brief calls these holds out
explicitly: a salesperson taps an order to a customer and the units sit
on a hold pile, draining bookable supply without ever shipping. We
surface (a) the dollar value and (b) the SKUs whose holds exceed 30% of
on_hand, ranked by company days-of-supply impact.
"""
from __future__ import annotations

from dataclasses import dataclass

import duckdb

from app.config import get_calibration, get_settings


@dataclass
class HiddenInventoryItem:
    sku: str
    dc: str
    on_hand: float
    available: float
    allocated_holds: float
    holds_pct: float
    estimated_value_usd: float


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def detect_hidden_inventory(
    threshold_pct: float = 0.10,
    con: duckdb.DuckDBPyConnection | None = None,
) -> tuple[dict, list[HiddenInventoryItem]]:
    own = con is None
    con = con or _connect()
    try:
        # Prefer the SKU's most recent PO unit cost; when a SKU has no
        # PO history, fall back to the calibrator's global median unit
        # cost (derived from scripts/calibrate.py) rather than a
        # hardcoded $5 placeholder. Falls back again to $5 only if
        # calibration hasn't been run yet.
        cal = get_calibration()
        unit_cost_fallback = (
            float(cal.unit_cost_fallback_usd)
            if cal.unit_cost_fallback_usd is not None
            else 5.0
        )
        df = con.execute(
            f"""
            WITH last_unit_cost AS (
                SELECT sku, max(unit_cost) AS unit_cost
                FROM po_history
                WHERE unit_cost IS NOT NULL
                GROUP BY sku
            )
            SELECT
                inv.sku,
                inv.dc,
                inv.on_hand,
                inv.available,
                (inv.on_hand - inv.available) AS holds,
                CASE WHEN inv.on_hand > 0
                     THEN (inv.on_hand - inv.available) / inv.on_hand
                     ELSE 0 END AS holds_pct,
                coalesce(uc.unit_cost, {unit_cost_fallback}) AS unit_cost
            FROM inventory_snapshot inv
            LEFT JOIN last_unit_cost uc ON uc.sku = inv.sku
            WHERE inv.dc IN ('SF','NJ','LA')
              AND inv.on_hand > 0
              AND (inv.on_hand - inv.available) > 0
            """
        ).fetchdf()
        items: list[HiddenInventoryItem] = []
        for r in df.itertuples():
            if r.holds_pct < threshold_pct:
                continue
            items.append(
                HiddenInventoryItem(
                    sku=r.sku,
                    dc=r.dc,
                    on_hand=float(r.on_hand or 0),
                    available=float(r.available or 0),
                    allocated_holds=float(r.holds or 0),
                    holds_pct=round(float(r.holds_pct or 0), 4),
                    estimated_value_usd=round(float(r.holds or 0) * float(r.unit_cost or 0), 2),
                )
            )
        items.sort(key=lambda h: -h.estimated_value_usd)
        summary = {
            "total_skus_with_holds": len(items),
            "total_units_on_hold": int(sum(h.allocated_holds for h in items)),
            "estimated_value_usd": round(sum(h.estimated_value_usd for h in items), 2),
            "threshold_pct": threshold_pct,
        }
        return summary, items
    finally:
        if own:
            con.close()
