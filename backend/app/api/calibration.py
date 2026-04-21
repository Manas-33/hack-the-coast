"""Calibration provenance endpoint.

Exposes `state/calibrated.json` — the data-derived overlays written by
`python -m scripts.calibrate` — so the frontend can show a small banner
("penalty averages calibrated from 18,804 chargebacks on 2026-04-21")
instead of asking the user to trust hand-picked yaml constants.

Returned keys are a subset of the calibration payload: we surface the
scalar overlays + row counts, but NOT the per-customer profile dict
(which can be hundreds of entries and is only needed by the engine).
"""
from __future__ import annotations

from fastapi import APIRouter

from app.config import get_calibration

router = APIRouter()


@router.get("/calibration")
def calibration() -> dict:
    cal = get_calibration()
    available = bool(cal.generated_at) and bool(cal.rows_scanned)

    # Preventability rows are sorted by copilot rate descending so the
    # UI can just render the list top-down. Each row carries the full
    # provenance (n_events, hhi, addressable) the /limitations page
    # and the drawer tooltip can quote verbatim.
    prev_rows = [
        {
            "cause_code": cause,
            "copilot": float(info.get("copilot", 0.0)),
            "manual": float(info.get("manual", 0.0)),
            "label": info.get("label") or cause,
            "method": info.get("method", "recurrence+addressable"),
            "n_events": int(info.get("n_events", 0)),
            "n_distinct_pairs": int(info.get("n_distinct_pairs", 0)),
            "recurrence_rate": float(info.get("recurrence_rate", 0.0)),
            "hhi": float(info.get("hhi", 0.0)),
            "addressable": bool(info.get("addressable", False)),
        }
        for cause, info in cal.cause_preventability.items()
    ]
    prev_rows.sort(key=lambda r: -r["copilot"])

    return {
        "available": available,
        "generated_at": cal.generated_at or None,
        "rows_scanned": cal.rows_scanned,
        "penalty_avg_by_cause": cal.penalty_avg_by_cause,
        "window_penalty": cal.window_penalty,
        "unit_cost_fallback_usd": cal.unit_cost_fallback_usd,
        "annual_chargeback_exposure_usd": cal.annual_chargeback_exposure_usd,
        "global_customer_profile": cal.global_customer_profile,
        "customers_profiled": len(cal.customer_profiles),
        "causes_calibrated": len(prev_rows),
        "cause_preventability": prev_rows,
    }
