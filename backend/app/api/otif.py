"""OTIF tracker per major customer."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Query

from app.engine.otif import estimate_customer_otif


router = APIRouter()


@router.get("/otif")
def get_otif(days: int = Query(default=90, ge=7, le=365)) -> dict:
    rows = estimate_customer_otif(lookback_days=days)
    return {
        "lookback_days": days,
        "customers": [asdict(r) for r in rows],
    }
