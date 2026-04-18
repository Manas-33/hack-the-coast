"""Transfer-vs-wait cost model.

For every imbalance candidate the engine compares two costs:

    wait_cost      = E[short-ship] + E[late-delivery] + OTIF revenue-at-risk + window-miss
    transfer_cost  = ceil(units / units_per_pallet) * cost_per_pallet[from->to]
                     * transfer_cost_multiplier + handling

We surface every input in the response so the UI can show "how we got
this number" on hover, per the project brief.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import duckdb

from app.config import get_cost_model_config, get_settings
from app.ingest.hygiene import ceil_pallets


@dataclass
class CostBreakdown:
    transfer_cost: float
    wait_cost: float
    savings: float
    components: dict[str, float] = field(default_factory=dict)
    inputs: dict[str, Any] = field(default_factory=dict)


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def get_freight_cost_per_pallet(
    con: duckdb.DuckDBPyConnection, from_dc: str, to_dc: str
) -> float:
    """Average $ per pallet on this lane, falling back to the global mean."""
    r = con.execute(
        """
        SELECT avg(cost_per_pallet)
        FROM freight_rates
        WHERE from_dc = ? AND to_dc = ? AND cost_per_pallet IS NOT NULL
        """,
        [from_dc, to_dc],
    ).fetchone()
    if r and r[0]:
        return float(r[0])
    r2 = con.execute(
        "SELECT avg(cost_per_pallet) FROM freight_rates WHERE cost_per_pallet IS NOT NULL"
    ).fetchone()
    return float((r2 or [200.0])[0] or 200.0)


def transfer_cost(
    units: float,
    units_per_pallet: float | None,
    from_dc: str,
    to_dc: str,
    con: duckdb.DuckDBPyConnection | None = None,
) -> tuple[float, dict[str, Any]]:
    cfg = get_cost_model_config()
    own = con is None
    con = con or _connect()
    try:
        cost_per_pallet = get_freight_cost_per_pallet(con, from_dc, to_dc)
        pallets = ceil_pallets(units, units_per_pallet or units)
        freight = pallets * cost_per_pallet * cfg.transfer_cost_multiplier
        handling = pallets * cfg.handling_cost_per_pallet
        total = freight + handling
        return total, {
            "pallets": pallets,
            "cost_per_pallet": round(cost_per_pallet, 2),
            "freight": round(freight, 2),
            "handling": round(handling, 2),
            "transfer_cost_multiplier": cfg.transfer_cost_multiplier,
            "from_dc": from_dc,
            "to_dc": to_dc,
        }
    finally:
        if own:
            con.close()


def expected_chargeback(
    units_at_risk: float,
    cause_code: str,
    customer: str | None,
    miss_probability: float,
) -> tuple[float, dict[str, Any]]:
    """E[chargeback] = P(miss) * (per-cause penalty, possibly customer-overridden)."""
    cfg = get_cost_model_config()
    code = (cause_code or "").upper()
    penalty = cfg.penalty_avg_by_cause.get(code, 0.0)
    if customer:
        ov = cfg.penalty_overrides_by_customer.get(customer.upper(), {})
        if code in ov:
            penalty = ov[code]
    e = miss_probability * penalty
    return e, {
        "cause_code": code,
        "penalty_avg": penalty,
        "miss_probability": miss_probability,
        "customer": customer,
        "units_at_risk": units_at_risk,
    }


def otif_revenue_at_risk(
    customer_score: float,
    customer_threshold: float,
    annual_customer_revenue: float,
) -> tuple[float, dict[str, Any]]:
    cfg = get_cost_model_config()
    if customer_score >= customer_threshold:
        return 0.0, {
            "customer_score": customer_score,
            "threshold": customer_threshold,
            "active": False,
        }
    drop_per_miss = cfg.otif_drop_per_miss
    pct_at_risk = cfg.otif_revenue_at_risk_pct * cfg.otif_weight
    val = annual_customer_revenue * pct_at_risk * drop_per_miss
    return val, {
        "drop_per_miss": drop_per_miss,
        "pct_at_risk": pct_at_risk,
        "annual_revenue": annual_customer_revenue,
        "active": True,
    }


def wait_cost(
    units_at_risk: float,
    cause_codes: list[str],
    customer: str | None,
    miss_probability: float,
    customer_score: float,
    customer_threshold: float,
    annual_customer_revenue: float,
    in_window_already: bool = False,
) -> tuple[float, dict[str, Any]]:
    cfg = get_cost_model_config()
    chargebacks: dict[str, dict[str, Any]] = {}
    cb_total = 0.0
    for code in cause_codes:
        amt, info = expected_chargeback(units_at_risk, code, customer, miss_probability)
        cb_total += amt
        chargebacks[code] = {"amount": round(amt, 2), **info}

    otif_val, otif_info = otif_revenue_at_risk(customer_score, customer_threshold, annual_customer_revenue)

    window_penalty = 0.0
    window_info: dict[str, Any] = {"active": False}
    if not in_window_already:
        window_penalty = cfg.window_miss_default_prob * cfg.window_penalty
        window_info = {
            "default_prob": cfg.window_miss_default_prob,
            "penalty": cfg.window_penalty,
            "amount": round(window_penalty, 2),
            "active": True,
        }

    total = cb_total + otif_val + window_penalty
    return total, {
        "chargebacks": chargebacks,
        "chargeback_total": round(cb_total, 2),
        "otif": otif_info,
        "otif_amount": round(otif_val, 2),
        "window": window_info,
        "wait_cost_total": round(total, 2),
    }


def evaluate_transfer_vs_wait(
    units: float,
    units_per_pallet: float | None,
    from_dc: str,
    to_dc: str,
    cause_codes: list[str],
    customer: str | None,
    miss_probability: float,
    customer_score: float,
    customer_threshold: float,
    annual_customer_revenue: float,
    in_window_already: bool = False,
    con: duckdb.DuckDBPyConnection | None = None,
) -> CostBreakdown:
    own = con is None
    con = con or _connect()
    try:
        wait, w_inputs = wait_cost(
            units_at_risk=units,
            cause_codes=cause_codes,
            customer=customer,
            miss_probability=miss_probability,
            customer_score=customer_score,
            customer_threshold=customer_threshold,
            annual_customer_revenue=annual_customer_revenue,
            in_window_already=in_window_already,
        )
        tx, t_inputs = transfer_cost(units, units_per_pallet, from_dc, to_dc, con=con)
        savings = wait - tx
        return CostBreakdown(
            transfer_cost=round(tx, 2),
            wait_cost=round(wait, 2),
            savings=round(savings, 2),
            components={
                "wait": round(wait, 2),
                "transfer": round(tx, 2),
                "savings": round(savings, 2),
            },
            inputs={"wait": w_inputs, "transfer": t_inputs, "units": units},
        )
    finally:
        if own:
            con.close()
