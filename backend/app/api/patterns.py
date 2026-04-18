"""Chargeback patterns view (5 panels for /patterns page)."""
from __future__ import annotations

import duckdb
from fastapi import APIRouter, Query

from app.config import get_settings
from app.ingest.hygiene import chargebacks_operational_clause


router = APIRouter()


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


@router.get("/patterns")
def get_patterns(
    operational_only: bool = Query(default=True),
    preventable_only: bool = Query(default=False),
    since_days: int = Query(default=540, ge=7, le=1825),
) -> dict:
    con = _connect()
    try:
        where = [f"doc_date >= CURRENT_DATE - INTERVAL '{int(since_days)}' DAY"]
        if operational_only:
            where.append(chargebacks_operational_clause())
        if preventable_only:
            where.append(
                "upper(coalesce(cause_code,'')) IN ('CRED02','CRED15','CRED12','CRED08','CRED11-F')"
            )
        clause = " AND ".join(where)

        top_causes = con.execute(
            f"""
            SELECT cause_code, max(cause_desc) AS cause_desc,
                   count(*) AS n, sum(amount) AS total_usd
            FROM chargebacks WHERE {clause}
            GROUP BY cause_code ORDER BY total_usd DESC NULLS LAST LIMIT 10
            """
        ).fetchdf().to_dict(orient="records")

        top_customers = con.execute(
            f"""
            SELECT customer_id, count(*) n, sum(amount) total_usd
            FROM chargebacks WHERE {clause}
            GROUP BY customer_id ORDER BY total_usd DESC NULLS LAST LIMIT 10
            """
        ).fetchdf().to_dict(orient="records")

        top_skus = con.execute(
            f"""
            SELECT sku_desc, count(*) n, sum(amount) total_usd
            FROM chargebacks WHERE {clause} AND sku_desc IS NOT NULL
            GROUP BY sku_desc ORDER BY total_usd DESC NULLS LAST LIMIT 10
            """
        ).fetchdf().to_dict(orient="records")

        dc_cause = con.execute(
            f"""
            SELECT dc, cause_code, sum(amount) total_usd
            FROM chargebacks WHERE {clause}
            GROUP BY dc, cause_code
            ORDER BY total_usd DESC NULLS LAST
            """
        ).fetchdf().to_dict(orient="records")

        monthly = con.execute(
            f"""
            SELECT date_trunc('month', doc_date) AS month,
                   sum(amount) AS total_usd, count(*) AS n
            FROM chargebacks WHERE {clause}
            GROUP BY month ORDER BY month
            """
        ).fetchdf().astype(str).to_dict(orient="records")

        totals = con.execute(
            f"SELECT count(*) AS events, sum(amount) AS total_usd FROM chargebacks WHERE {clause}"
        ).fetchone()

        return {
            "filters": {
                "operational_only": operational_only,
                "preventable_only": preventable_only,
                "since_days": since_days,
            },
            "panels": {
                "top_causes": top_causes,
                "top_customers": top_customers,
                "top_skus": top_skus,
                "dc_cause_heatmap": dc_cause,
                "monthly_trend": monthly,
            },
            "totals": {
                "events": int(totals[0] or 0) if totals else 0,
                "total_usd": float(totals[1] or 0) if totals else 0,
            },
        }
    finally:
        con.close()
