"""OTIF (On Time, In Full) estimator per major customer.

OTIF is computed against the customer's contractual delivery window, not
PoP's internal targets. We estimate a rolling 90-day score from
sales/PO joins and surface the gap to threshold so the Decision Drawer
can quantify "every miss costs us X% of next-quarter volume".
"""
from __future__ import annotations

from dataclasses import dataclass

import duckdb

from app.config import get_cost_model_config, get_settings
from app.ingest.hygiene import normalise_customer_key


@dataclass
class CustomerOtif:
    customer_key: str
    score: float
    threshold: float
    gap_to_threshold: float
    sample_lines: int
    last_chargeback_usd: float           # operational chargebacks only
    tpr_exposure_usd: float              # trade-promo / markdown / slotting $
    on_time_rate: float
    fill_rate: float


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


# Per-channel OTIF thresholds. Mass merchandisers and clubs enforce the
# strictest scorecards (Walmart/Costco class), distributors and chains
# slightly looser, indie/herbal/gift channels lower or no formal SLA.
# These mirror common retail trade-compliance norms.
_CHANNEL_THRESHOLD: dict[str, float] = {
    "Mass": 98.0,
    "Club": 98.0,
    "Dollar": 97.0,
    "Drug": 97.0,
    "Dist-Drug": 96.0,
    "Dist-Food": 96.0,
    "Dist-HF": 96.0,
    "Dist-Conv": 96.0,
    "Sub-D": 96.0,
    "Chain": 96.0,
    "Supermarket": 95.0,
    "Grocery": 95.0,
    "Food": 95.0,
    "Hardware": 95.0,
    "Health Food/VMS": 94.0,
    "Treasure/Disc": 94.0,
    "Online": 93.0,
    "E-Comm": 93.0,
    "Online Mail Ord": 93.0,
    "Sports": 93.0,
    "Practitioner": 92.0,
    "House/Other": 92.0,
    "Herbal": 92.0,
    "Gift Shop": 90.0,
    "Asian Market": 90.0,
    "Hong Kong Marke": 90.0,
    "AM-Others": 90.0,
    "Export": 90.0,
}


def _threshold_for(customer_type: str | None, default: float = 95.0) -> float:
    """Map sales.customer_type to a trade-compliance OTIF threshold."""
    if not customer_type:
        return default
    return _CHANNEL_THRESHOLD.get(customer_type.strip(), default)


def estimate_customer_otif(
    customer_key: str | None = None,
    lookback_days: int = 90,
    con: duckdb.DuckDBPyConnection | None = None,
) -> list[CustomerOtif]:
    """Return OTIF estimates for major customers.

    fill_rate = qty_invoiced / qty_ordered (proxy: PO-side aggregation)
    on_time_rate = receipt_date <= promised_ship_date

    PoP's data doesn't carry a customer-side promised-delivery date in a
    clean column, so we estimate on-time at the inbound PO layer (vendor
    -> PoP) and fold customer-side late penalties via chargeback history.
    """
    cfg = get_cost_model_config()
    own_con = con is None
    if con is None:
        con = _connect()
    try:
        threshold_map = {k.upper(): v for k, v in cfg.otif_thresholds.items()}

        lookback_days = int(lookback_days)

        # The dataset is historical: sales and chargebacks may have
        # different end dates. Anchor each table's lookback window to
        # its OWN max doc_date so the page is always populated with the
        # freshest data available per source.
        anchor_row = con.execute(
            """
            SELECT
              (SELECT MAX(doc_date) FROM sales)       AS sales_anchor,
              (SELECT MAX(doc_date) FROM chargebacks) AS cb_anchor
            """
        ).fetchone()
        sales_anchor = anchor_row[0] if anchor_row else None
        cb_anchor = anchor_row[1] if anchor_row else None
        if sales_anchor is None and cb_anchor is None:
            return []

        # Aggregate sales lines per customer in the lookback window.
        # ANY_VALUE picks an arbitrary customer_type per customer; in
        # practice each customer_id has a single type assigned in the
        # source data so this is deterministic.
        sales_sql = f"""
        SELECT customer_id,
               ANY_VALUE(customer_type) AS customer_type,
               COUNT(*) AS lines,
               SUM(coalesce(qty_base, quantity, 0)) AS units
        FROM sales
        WHERE doc_date >= DATE '{sales_anchor}' - INTERVAL '{lookback_days}' DAY
          AND doc_date <= DATE '{sales_anchor}'
        GROUP BY customer_id
        """
        sales_df = con.execute(sales_sql).fetchdf() if sales_anchor else None

        # Fallback lookup: for customers with chargebacks but no recent
        # sales rows, pull customer_type from the full sales history so
        # we can still pick a per-channel threshold.
        type_fallback_sql = "SELECT customer_id, ANY_VALUE(customer_type) AS ct FROM sales GROUP BY customer_id"
        type_fallback_df = con.execute(type_fallback_sql).fetchdf()
        type_lookup: dict[str, str] = {
            str(r.customer_id): str(r.ct or "") for r in type_fallback_df.itertuples()
        }

        # Aggregate chargebacks per customer in the same window. The
        # sop_number-level join is too sparse to be informative for the
        # opaque customer codes in this dataset, so we use a customer-
        # level miss rate (operational chargebacks divided by sales lines)
        # as the on-time / fill proxy. This matches what an ops manager
        # would see on a customer scorecard.
        # Real operational cause codes (verified against the data
        # dictionary - CRED02/CRED15 are trade-promo/markdown fees, NOT
        # short-ship/late-delivery as their short labels imply).
        #
        # late_lines  = on-time misses (shipping penalty + delivery window)
        # short_lines = in-full misses (compliance / freight short / SDT)
        # miss_lines  = ALL operational misses (OTIF composite numerator)
        # cb_total    = $ from operational causes only (used for ranking)
        # tpr_total   = $ from commercial/promo causes (separate column)
        tpr_codes = [c.upper() for c in cfg.tpr_cause_codes]
        tpr_in = ",".join(f"'{c}'" for c in tpr_codes)
        cb_sql = f"""
        SELECT customer_id,
               SUM(CASE WHEN UPPER(cause_code) NOT IN ({tpr_in})
                        THEN amount ELSE 0 END)  AS cb_total,
               SUM(CASE WHEN UPPER(cause_code) IN ({tpr_in})
                        THEN amount ELSE 0 END)  AS tpr_total,
               SUM(CASE WHEN UPPER(cause_code) IN ('CRED11-F','CRED12')
                        THEN 1 ELSE 0 END) AS late_lines,
               SUM(CASE WHEN UPPER(cause_code) IN ('CRED11-O','CRED18','CRED-SDT')
                        THEN 1 ELSE 0 END) AS short_lines,
               SUM(CASE WHEN UPPER(cause_code) IN
                          ('CRED11-F','CRED11-O','CRED12','CRED18','CRED-SDT')
                        THEN 1 ELSE 0 END) AS miss_lines,
               SUM(CASE WHEN UPPER(cause_code) NOT IN ({tpr_in})
                        THEN 1 ELSE 0 END) AS cb_count
        FROM chargebacks
        WHERE doc_date >= DATE '{cb_anchor}' - INTERVAL '{lookback_days}' DAY
          AND doc_date <= DATE '{cb_anchor}'
        GROUP BY customer_id
        """
        cb_df = con.execute(cb_sql).fetchdf() if cb_anchor else None
        cb_lookup = (
            {str(r.customer_id): r for r in cb_df.itertuples()} if cb_df is not None else {}
        )

        # Union: every customer that appears in EITHER sales or
        # chargebacks in their respective windows. A customer with
        # chargebacks but no recent sales rows (common when chargebacks
        # lag invoicing) is still demo-relevant - we use cb_count as the
        # line proxy in that case so on_time/fill rates are well-defined.
        sales_lookup: dict[str, tuple[int, str]] = (
            {
                str(r.customer_id): (int(r.lines or 0), str(r.customer_type or ""))
                for r in sales_df.itertuples()
            }
            if sales_df is not None
            else {}
        )
        all_customers = set(sales_lookup) | set(cb_lookup)
        if not all_customers:
            return []

        results: dict[str, dict] = {}
        for raw in all_customers:
            raw = str(raw or "").strip()
            if not raw:
                continue
            mapped = normalise_customer_key(raw)
            key = mapped if mapped in threshold_map else raw
            if customer_key is not None and key.upper() != customer_key.upper():
                continue
            bucket = results.setdefault(
                key,
                {
                    "lines": 0,
                    "cb_total": 0.0,
                    "tpr_total": 0.0,
                    "miss_lines": 0,
                    "late_lines": 0,
                    "short_lines": 0,
                    "cb_count": 0,
                    "customer_type": "",
                    "is_major": key in threshold_map,
                    "raw_ids": set(),
                },
            )
            sl = sales_lookup.get(raw)
            if sl is not None:
                bucket["lines"] += sl[0]
                if not bucket["customer_type"] and sl[1]:
                    bucket["customer_type"] = sl[1]
            if not bucket["customer_type"]:
                bucket["customer_type"] = type_lookup.get(raw, "")
            bucket["raw_ids"].add(raw)
            cb = cb_lookup.get(raw)
            if cb is not None:
                bucket["cb_total"] += float(cb.cb_total or 0)
                bucket["tpr_total"] += float(cb.tpr_total or 0)
                bucket["miss_lines"] += int(cb.miss_lines or 0)
                bucket["late_lines"] += int(cb.late_lines or 0)
                bucket["short_lines"] += int(cb.short_lines or 0)
                bucket["cb_count"] += int(cb.cb_count or 0)

        out: list[CustomerOtif] = []
        for key, b in results.items():
            # Use sales lines as the denominator when present; fall back
            # to chargeback event count for customers with chargebacks
            # but no sales rows in the same window. This keeps the
            # rate well-defined and ensures the M-prefix top-spender
            # customers (who dominate chargeback dollars) appear.
            denom_source = b["lines"] if b["lines"] > 0 else b["cb_count"]
            lines = max(denom_source, 1)
            late = min(b["late_lines"], lines)
            short = min(b["short_lines"], lines)
            miss = min(b["miss_lines"], lines)
            on_time_rate = max(0.0, 1.0 - (late / lines))
            fill_rate = max(0.0, 1.0 - (short / lines))
            # Composite OTIF = OnTime AND InFull. We use the union of
            # the two miss buckets (an order is OTIF-failed if EITHER
            # leg fails) rather than multiplying the two rates, which
            # would double-count orders that fail both.
            otif_rate = max(0.0, 1.0 - (miss / lines))
            # Major-customer name overrides take precedence; otherwise
            # pick a per-channel threshold from the customer_type map.
            if key in threshold_map:
                threshold_pct = threshold_map[key]
            else:
                threshold_pct = _threshold_for(b["customer_type"])
            threshold_ratio = threshold_pct / 100.0
            out.append(
                CustomerOtif(
                    customer_key=key,
                    score=round(otif_rate, 4),
                    threshold=round(threshold_ratio, 4),
                    gap_to_threshold=round(otif_rate - threshold_ratio, 4),
                    sample_lines=b["lines"],
                    last_chargeback_usd=round(b["cb_total"], 2),
                    tpr_exposure_usd=round(b["tpr_total"], 2),
                    on_time_rate=round(on_time_rate, 4),
                    fill_rate=round(fill_rate, 4),
                )
            )
        # Sort: customers with operational chargebacks first (these are
        # the demo-relevant rows), then by widening gap-to-threshold so
        # the worst OTIF performers bubble up.
        out.sort(key=lambda c: (-c.last_chargeback_usd, c.gap_to_threshold))
        return out[:25]
    finally:
        if own_con:
            con.close()
