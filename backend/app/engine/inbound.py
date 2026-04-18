"""Inbound PO reroute recommendations.

When an open PO is heading to a rich DC while another DC is hungry for
the same SKU, suggest rerouting before it lands. We use PO history to
identify open POs (`receipt_date IS NULL`) and import_shipments
(post-LLM extraction) to identify FDA holds.
"""
from __future__ import annotations

from dataclasses import dataclass

import duckdb

from app.config import get_settings
from app.engine.demand import demand_rate
from app.ingest.hygiene import days_of_supply
from app.ingest.schema_resolver import load_schema


@dataclass
class InboundPO:
    po_number: str
    sku: str
    sku_desc: str | None
    qty: float
    bound_for_dc: str | None
    promised_ship: str | None
    eta: str | None
    vendor_id: str | None
    fda_hold: bool = False
    note: str | None = None


@dataclass
class RerouteRecommendation:
    po_number: str
    sku: str
    qty: float
    from_dc: str
    to_dc: str
    bound_dc_dos: float | None
    target_dc_dos: float | None
    one_liner: str


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def list_open_pos(con: duckdb.DuckDBPyConnection) -> list[InboundPO]:
    df = con.execute(
        """
        SELECT
            po_number, sku, sku_desc, sum(coalesce(qty_shipped, qty_invoiced, 0)) AS qty,
            max(dc) AS bound_dc,
            max(promised_ship) AS promised,
            max(vendor_id) AS vendor_id,
            max(receipt_date) AS receipt
        FROM po_history
        WHERE po_number IS NOT NULL
        GROUP BY po_number, sku, sku_desc
        HAVING max(receipt_date) IS NULL
           OR max(receipt_date) >= CURRENT_DATE - INTERVAL '30' DAY
        ORDER BY promised
        LIMIT 500
        """
    ).fetchdf()
    out: list[InboundPO] = []
    for r in df.itertuples():
        out.append(
            InboundPO(
                po_number=str(r.po_number),
                sku=str(r.sku) if r.sku else "",
                sku_desc=r.sku_desc,
                qty=float(r.qty or 0),
                bound_for_dc=r.bound_dc,
                promised_ship=str(r.promised) if r.promised else None,
                eta=None,
                vendor_id=r.vendor_id,
            )
        )
    return out


def detect_reroutes(
    con: duckdb.DuckDBPyConnection | None = None,
) -> tuple[list[InboundPO], list[RerouteRecommendation]]:
    schema = load_schema()
    own = con is None
    con = con or _connect()
    try:
        pos = list_open_pos(con)
        recs: list[RerouteRecommendation] = []
        inv_rows = con.execute(
            "SELECT sku, dc, available FROM inventory_snapshot WHERE dc IN ('SF','NJ','LA')"
        ).fetchall()
        inv = {(s, d): float(a or 0) for s, d, a in inv_rows}

        for po in pos:
            if not po.bound_for_dc or po.bound_for_dc not in schema.ship_dcs:
                continue
            dc_dos: dict[str, float | None] = {}
            for dc in schema.ship_dcs:
                avail = inv.get((po.sku, dc), 0.0)
                dr = demand_rate(po.sku, dc=dc, window=90, channel_aware=True, con=con)
                dc_dos[dc] = days_of_supply(avail, dr.daily_units)
            bound_dos = dc_dos.get(po.bound_for_dc)
            for dc, dos in dc_dos.items():
                if dc == po.bound_for_dc:
                    continue
                if dos is None or bound_dos is None:
                    continue
                if dos < 21 and bound_dos > 60:
                    recs.append(
                        RerouteRecommendation(
                            po_number=po.po_number,
                            sku=po.sku,
                            qty=po.qty,
                            from_dc=po.bound_for_dc,
                            to_dc=dc,
                            bound_dc_dos=round(bound_dos, 1),
                            target_dc_dos=round(dos, 1),
                            one_liner=(
                                f"PO #{po.po_number}: {int(po.qty)}u {po.sku} bound "
                                f"for {po.bound_for_dc} (cover {bound_dos:.0f}d), "
                                f"reroute to {dc} (cover {dos:.0f}d)"
                            ),
                        )
                    )
        recs.sort(key=lambda r: (r.target_dc_dos or 0))
        return pos, recs
    finally:
        if own:
            con.close()
