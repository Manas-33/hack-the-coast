"""Channel-aware demand-rate calculation.

Per the project brief, demand for Asian-Ethnic SKUs spikes around
Lunar-New-Year and other seasonal moments and is poorly served by a flat
rolling mean. eCom is long-tailed and bursty. The rest behave like
typical CPG.

`demand_rate(sku, dc, window=28, channel_aware=True)` returns daily-units
at the requested DC (or the company total if dc is None).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import duckdb

from app.config import get_settings
from app.ingest.schema_resolver import load_schema


@dataclass
class DemandRate:
    sku: str
    dc: str | None
    daily_units: float
    method: str
    window_days: int
    sample_days: int
    spike_multiplier: float | None = None


def _channel_for_sku_dc(con: duckdb.DuckDBPyConnection, sku: str, dc: str | None) -> str:
    """Return the dominant sales-channel string for the (sku, dc) over the lookback window."""
    where = ["s.sku = ?"]
    params: list[object] = [sku]
    if dc:
        where.append("s.dc = ?")
        params.append(dc)
    sql = f"""
        SELECT k.sales_channel, sum(coalesce(s.qty_base, s.quantity, 0)) AS units
        FROM sales s
        LEFT JOIN sales_channel_key k ON k.salesperson_id = s.salesperson_id
        WHERE {' AND '.join(where)}
          AND s.doc_date >= CURRENT_DATE - INTERVAL '90' DAY
        GROUP BY 1
        ORDER BY 2 DESC NULLS LAST
        LIMIT 1
    """
    r = con.execute(sql, params).fetchone()
    return (r[0] if r and r[0] else "default") or "default"


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def demand_rate(
    sku: str,
    dc: str | None = None,
    window: int = 28,
    channel_aware: bool = True,
    as_of: date | None = None,
    con: duckdb.DuckDBPyConnection | None = None,
) -> DemandRate:
    schema = load_schema()
    own_con = con is None
    if con is None:
        con = _connect()
    try:
        as_of = as_of or date.today()
        start = as_of - timedelta(days=window)

        where = ["s.sku = ?", "s.doc_date BETWEEN ? AND ?"]
        params: list[object] = [sku, start, as_of]
        if dc:
            where.append("s.dc = ?")
            params.append(dc)
        sql = f"""
            SELECT sum(coalesce(s.qty_base, s.quantity, 0)) AS total_units,
                   count(DISTINCT CAST(s.doc_date AS DATE)) AS sample_days
            FROM sales s
            WHERE {' AND '.join(where)}
              AND upper(s.sop_type) IN ('INVOICE', 'INVOICES', 'INV')
        """
        r = con.execute(sql, params).fetchone()
        total = float((r or [0, 0])[0] or 0.0)
        sample_days = int((r or [0, 0])[1] or 0)

        rolling_mean = total / max(window, 1)

        method = "rolling_mean"
        spike_mult: float | None = None
        if channel_aware:
            channel = _channel_for_sku_dc(con, sku, dc)
            policy = schema.channel_policy.get(channel) or schema.channel_policy.get("default", "rolling_mean")
            method = policy

            if policy == "spike_aware":
                spike_window = schema.spike_window_days
                base_window = schema.spike_baseline_days
                spike_sql_params: list[object] = [sku]
                spike_where = ["sku = ?"]
                if dc:
                    spike_where.append("dc = ?")
                    spike_sql_params.append(dc)
                spike_where.append("upper(sop_type) IN ('INVOICE', 'INVOICES', 'INV')")
                spike_where.append("doc_date BETWEEN ? AND ?")
                spike_sql_params += [as_of - timedelta(days=spike_window), as_of]
                rs = con.execute(
                    f"""
                    SELECT sum(coalesce(qty_base, quantity, 0))
                    FROM sales WHERE {' AND '.join(spike_where)}
                    """,
                    spike_sql_params,
                ).fetchone()
                recent = float((rs or [0])[0] or 0.0)
                recent_rate = recent / max(spike_window, 1)
                base_rate = total / max(window, 1)
                if base_rate > 0:
                    spike_mult = max(1.0, recent_rate / base_rate)
                    rolling_mean = base_rate * spike_mult

            elif policy == "croston":
                non_zero = con.execute(
                    f"""
                    SELECT CAST(doc_date AS DATE) d, sum(coalesce(qty_base, quantity, 0)) units
                    FROM sales s
                    WHERE {' AND '.join(where)}
                      AND upper(s.sop_type) IN ('INVOICE','INVOICES','INV')
                    GROUP BY 1
                    HAVING units > 0
                    ORDER BY d
                    """,
                    params,
                ).fetchall()
                if non_zero:
                    avg_demand = sum(u for _, u in non_zero) / len(non_zero)
                    inter_intervals = []
                    prev = None
                    for d, _ in non_zero:
                        if prev is not None:
                            inter_intervals.append((d - prev).days)
                        prev = d
                    avg_interval = (
                        sum(inter_intervals) / len(inter_intervals) if inter_intervals else 1.0
                    )
                    if avg_interval > 0:
                        rolling_mean = avg_demand / avg_interval

        return DemandRate(
            sku=sku,
            dc=dc,
            daily_units=rolling_mean,
            method=method,
            window_days=window,
            sample_days=sample_days,
            spike_multiplier=spike_mult,
        )
    finally:
        if own_con:
            con.close()


def demand_rate_all_dcs(sku: str) -> dict[str, DemandRate]:
    """Convenience: rates for all ship_dcs."""
    schema = load_schema()
    con = _connect()
    try:
        return {dc: demand_rate(sku, dc=dc, con=con) for dc in schema.ship_dcs}
    finally:
        con.close()
