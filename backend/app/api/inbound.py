"""Inbound PO + reroute endpoints."""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from app.engine.decision_store import DecisionRecord, now_iso, upsert
from app.engine.inbound import detect_reroutes
from app.export.salespad_writer import append_decision_row


router = APIRouter()


@router.get("/inbound")
def get_inbound() -> dict:
    pos, recs = detect_reroutes()
    return {
        "open_pos": [asdict(p) for p in pos[:200]],
        "reroute_recommendations": [asdict(r) for r in recs[:200]],
    }


@router.post("/inbound/{po_number}/reroute")
def approve_reroute(po_number: str, payload: dict) -> dict:
    from_dc = payload.get("from_dc")
    to_dc = payload.get("to_dc")
    actor = payload.get("actor", "demo-user")
    decision = {
        "decision_id": f"PO-{po_number}-{to_dc}",
        "action": "REROUTE",
        "sku": payload.get("sku"),
        "from_dc": from_dc,
        "to_dc": to_dc,
        "qty": payload.get("qty"),
        "one_liner": payload.get("one_liner"),
        "po_number": po_number,
        "cost_breakdown": {},
    }
    file_path, row_num = append_decision_row(kind="REROUTE", decision=decision, actor=actor)
    rec = DecisionRecord(
        decision_id=decision["decision_id"],
        status="approved",
        action="REROUTE",
        sku=str(payload.get("sku") or ""),
        payload=decision,
        actor=actor,
        timestamp=now_iso(),
        outbox_file=file_path,
        outbox_row=row_num,
    )
    upsert(rec)
    return {
        "po_number": po_number,
        "approved": True,
        "outbox_file": file_path,
        "outbox_row": row_num,
    }
