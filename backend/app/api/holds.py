"""Hidden inventory / salesperson hold endpoints."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Query

from app.engine.holds import detect_hidden_inventory


router = APIRouter()


@router.get("/holds")
def get_holds(threshold_pct: float = Query(default=0.10, ge=0.0, le=1.0)) -> dict:
    summary, items = detect_hidden_inventory(threshold_pct=threshold_pct)
    return {
        "summary": summary,
        "items": [asdict(i) for i in items[:200]],
    }
