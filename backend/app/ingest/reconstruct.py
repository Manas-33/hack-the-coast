"""Backward inventory reconstruction.

Walks back from the current snapshot using PO receipts (incoming),
transfers (lateral), and sales (outgoing) to estimate what `available`
was at any historical (sku, dc, date). Confidence decays each day we walk
back per `confidence_decay_per_day` in config.

Materialises a weekly `inventory_history` table for the last 18 months
which the backtest queries.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Iterable

import duckdb
import pandas as pd

from app.config import get_cost_model_config, get_settings


@dataclass
class ReconstructedPoint:
    sku: str
    dc: str
    as_of_date: date
    estimated_on_hand: float
    estimated_available: float
    confidence: float


def _connect_rw() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)))


def reconstruct_inventory(
    con: duckdb.DuckDBPyConnection,
    sku: str,
    dc: str,
    target_date: date,
) -> ReconstructedPoint:
    """Reconstruct (estimated_on_hand, confidence) at (sku, dc, target_date).

    Logic:
        on_hand(t) = on_hand(today)
                   + sum(sales_qty between t and today)        # we shipped these AFTER t
                   - sum(po_receipts between t and today)      # arrived AFTER t
                   - sum(net_transfers_in between t and today) # arrived AFTER t
        confidence = decay_per_day ^ (today - t).days
    """
    cfg = get_cost_model_config()
    today = date.today()
    if target_date >= today:
        target_date = today

    snap = con.execute(
        "SELECT on_hand, available FROM inventory_snapshot WHERE sku = ? AND dc = ?",
        [sku, dc],
    ).fetchone()
    if not snap:
        return ReconstructedPoint(sku, dc, target_date, 0.0, 0.0, 0.0)
    on_hand_now = float(snap[0] or 0.0)
    available_now = float(snap[1] or 0.0)
    holds_now = max(0.0, on_hand_now - available_now)

    sold = con.execute(
        """
        SELECT coalesce(sum(qty_base), 0)
        FROM sales
        WHERE sku = ? AND dc = ?
          AND doc_date BETWEEN ? AND ?
          AND upper(sop_type) IN ('INVOICE', 'INVOICES', 'INV')
        """,
        [sku, dc, target_date, today],
    ).fetchone()
    sold_units = float((sold or [0])[0] or 0.0)

    received = con.execute(
        """
        SELECT coalesce(sum(qty_invoiced), 0)
        FROM po_history
        WHERE sku = ? AND dc = ?
          AND receipt_date BETWEEN ? AND ?
        """,
        [sku, dc, target_date, today],
    ).fetchone()
    received_units = float((received or [0])[0] or 0.0)

    transfers = con.execute(
        """
        SELECT
          coalesce(sum(CASE WHEN to_dc = ? THEN qty ELSE 0 END), 0) AS into_dc,
          coalesce(sum(CASE WHEN from_dc = ? THEN qty ELSE 0 END), 0) AS out_dc
        FROM transfer_history
        WHERE sku = ?
          AND doc_date BETWEEN ? AND ?
        """,
        [dc, dc, sku, target_date, today],
    ).fetchone()
    into_dc = float((transfers or [0, 0])[0] or 0.0)
    out_dc = float((transfers or [0, 0])[1] or 0.0)

    estimated_on_hand = max(0.0, on_hand_now + sold_units + out_dc - received_units - into_dc)
    estimated_available = max(0.0, estimated_on_hand - holds_now)

    days_back = max(0, (today - target_date).days)
    confidence = float(cfg.confidence_decay_per_day) ** days_back
    return ReconstructedPoint(
        sku=sku,
        dc=dc,
        as_of_date=target_date,
        estimated_on_hand=estimated_on_hand,
        estimated_available=estimated_available,
        confidence=confidence,
    )


def materialise_inventory_history(
    con: duckdb.DuckDBPyConnection,
    months_back: int = 18,
    cadence_days: int = 7,
) -> int:
    """Build `inventory_history` table at weekly granularity for last N months.

    Vectorised: for each (sku, dc) we apply the same backward walk in
    SQL using running sums, which is far faster than per-cell calls.
    Returns row count written.
    """
    cfg = get_cost_model_config()
    today = date.today()
    earliest = today - timedelta(days=30 * months_back)

    skus = con.execute("SELECT DISTINCT sku FROM inventory_snapshot WHERE sku IS NOT NULL").fetchall()
    dcs = con.execute("SELECT DISTINCT dc FROM inventory_snapshot WHERE dc IS NOT NULL").fetchall()
    sku_count = len(skus)
    dc_count = len(dcs)
    if sku_count == 0 or dc_count == 0:
        return 0

    con.execute("DROP TABLE IF EXISTS inventory_history")
    con.execute(
        """
        CREATE TABLE inventory_history (
            sku                 VARCHAR,
            dc                  VARCHAR,
            as_of_date          DATE,
            estimated_on_hand   DOUBLE,
            estimated_available DOUBLE,
            confidence          DOUBLE
        )
        """
    )

    inv = con.execute(
        "SELECT sku, dc, on_hand, available FROM inventory_snapshot"
    ).fetchdf()
    inv["holds"] = (inv["on_hand"].fillna(0) - inv["available"].fillna(0)).clip(lower=0)
    snap_idx = {(r.sku, r.dc): r for r in inv.itertuples()}

    sales_df = con.execute(
        """
        SELECT sku, dc, CAST(doc_date AS DATE) AS d, sum(coalesce(qty_base, quantity, 0)) AS units
        FROM sales
        WHERE doc_date IS NOT NULL
          AND upper(sop_type) IN ('INVOICE', 'INVOICES', 'INV')
          AND CAST(doc_date AS DATE) >= ?
        GROUP BY 1, 2, 3
        """,
        [earliest],
    ).fetchdf()
    po_df = con.execute(
        """
        SELECT sku, dc, CAST(receipt_date AS DATE) AS d, sum(coalesce(qty_invoiced, qty_shipped, 0)) AS units
        FROM po_history
        WHERE receipt_date IS NOT NULL
          AND CAST(receipt_date AS DATE) >= ?
        GROUP BY 1, 2, 3
        """,
        [earliest],
    ).fetchdf()
    tx_df = con.execute(
        """
        SELECT sku, from_dc, to_dc, CAST(doc_date AS DATE) AS d, sum(qty) AS units
        FROM transfer_history
        WHERE doc_date IS NOT NULL
          AND CAST(doc_date AS DATE) >= ?
        GROUP BY 1, 2, 3, 4
        """,
        [earliest],
    ).fetchdf()

    rows: list[tuple] = []
    grid_dates = []
    d = today
    while d >= earliest:
        grid_dates.append(d)
        d -= timedelta(days=cadence_days)

    def _to_date(v):
        if v is None:
            return None
        if isinstance(v, datetime):
            return v.date()
        if hasattr(v, "to_pydatetime"):
            return v.to_pydatetime().date()
        if isinstance(v, date):
            return v
        return v

    sales_lookup: dict[tuple, dict] = {}
    for r in sales_df.itertuples():
        key = (r.sku, r.dc)
        sales_lookup.setdefault(key, {})[_to_date(r.d)] = float(r.units or 0)
    po_lookup: dict[tuple, dict] = {}
    for r in po_df.itertuples():
        key = (r.sku, r.dc)
        po_lookup.setdefault(key, {})[_to_date(r.d)] = float(r.units or 0)
    tx_in: dict[tuple, dict] = {}
    tx_out: dict[tuple, dict] = {}
    for r in tx_df.itertuples():
        d_key = _to_date(r.d)
        if r.to_dc:
            tx_in.setdefault((r.sku, r.to_dc), {})[d_key] = (
                tx_in.setdefault((r.sku, r.to_dc), {}).get(d_key, 0.0) + float(r.units or 0)
            )
        if r.from_dc:
            tx_out.setdefault((r.sku, r.from_dc), {})[d_key] = (
                tx_out.setdefault((r.sku, r.from_dc), {}).get(d_key, 0.0) + float(r.units or 0)
            )

    decay = float(cfg.confidence_decay_per_day)

    for (sku_dc), snap in snap_idx.items():
        sku, dc = sku_dc
        on_hand_now = float(snap.on_hand or 0)
        holds = float(snap.holds or 0)
        sales_for = sales_lookup.get(sku_dc, {})
        po_for = po_lookup.get(sku_dc, {})
        in_for = tx_in.get(sku_dc, {})
        out_for = tx_out.get(sku_dc, {})

        running_sold = 0.0
        running_received = 0.0
        running_in = 0.0
        running_out = 0.0

        d = today
        while d >= earliest:
            sold_d = sales_for.get(d, 0.0)
            recv_d = po_for.get(d, 0.0)
            in_d = in_for.get(d, 0.0)
            out_d = out_for.get(d, 0.0)
            running_sold += sold_d
            running_received += recv_d
            running_in += in_d
            running_out += out_d
            est_on_hand = max(
                0.0,
                on_hand_now + running_sold + running_out - running_received - running_in,
            )
            est_avail = max(0.0, est_on_hand - holds)
            days_back = (today - d).days
            conf = decay ** days_back
            if d in {gd for gd in grid_dates}:
                rows.append((sku, dc, d, est_on_hand, est_avail, conf))
            d -= timedelta(days=1)

    if rows:
        df = pd.DataFrame(
            rows,
            columns=[
                "sku",
                "dc",
                "as_of_date",
                "estimated_on_hand",
                "estimated_available",
                "confidence",
            ],
        )
        con.register("__df_hist", df)
        con.execute("INSERT INTO inventory_history SELECT * FROM __df_hist")
        con.unregister("__df_hist")

    return len(rows)


if __name__ == "__main__":  # pragma: no cover
    con = _connect_rw()
    n = materialise_inventory_history(con)
    print(f"inventory_history: {n} rows")
    con.close()
