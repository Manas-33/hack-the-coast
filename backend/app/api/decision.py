"""GET /api/decision/{id} and approve/reject mutations.

The GET path returns the merged engine recommendation + agent rationale
(via Vertex AI gemini-3.1-pro-preview, with a deterministic stub
fallback when offline). Approving writes a row to /outbox and an
audit-log entry to state/decisions.jsonl.
"""
from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException

from app.agent.runner import explain_decision
from app.engine.decision_store import DecisionRecord, get, now_iso, upsert
from app.engine.imbalance import detect_imbalances
from app.engine.inbound import detect_reroutes
from app.export.salespad_writer import append_decision_row


router = APIRouter()


def _all_live_decisions() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for d in detect_imbalances():
        row = asdict(d)
        row["kind"] = "imbalance"
        out[d.decision_id] = row
    _, reroutes = detect_reroutes()
    for r in reroutes:
        did = f"PO-{r.po_number}-{r.to_dc}"
        out[did] = {
            "kind": "reroute",
            "decision_id": did,
            "action": "REROUTE",
            "severity": "MED",
            "sku": r.sku,
            "from_dc": r.from_dc,
            "to_dc": r.to_dc,
            "qty": r.qty,
            "one_liner": r.one_liner,
            "risk_score": 0.55,
            "po_number": r.po_number,
            "cost_breakdown": {},
        }
    return out


@router.get("/decision/{decision_id}")
def get_decision(decision_id: str, refresh: bool = False) -> dict:
    decisions = _all_live_decisions()
    decision = decisions.get(decision_id)
    if not decision:
        existing = get(decision_id)
        if not existing:
            raise HTTPException(status_code=404, detail=f"unknown decision_id={decision_id}")
        decision = existing.payload

    agent = explain_decision(decision, force_refresh=refresh)
    state = get(decision_id)

    return {
        "decision": decision,
        "agent": agent.to_dict(),
        "state": (
            {
                "status": state.status,
                "actor": state.actor,
                "updated_at": state.timestamp,
                "outbox_file": state.outbox_file,
                "outbox_row": state.outbox_row,
            }
            if state
            else {"status": "pending"}
        ),
    }


@router.post("/decision/{decision_id}/approve")
def approve_decision(decision_id: str, actor: str = "demo-user") -> dict:
    decisions = _all_live_decisions()
    decision = decisions.get(decision_id)
    if not decision:
        existing = get(decision_id)
        if not existing:
            raise HTTPException(status_code=404, detail=f"unknown decision_id={decision_id}")
        decision = existing.payload

    file_path, row_num = append_decision_row(
        kind=str(decision.get("action", "TRANSFER")), decision=decision, actor=actor
    )
    rec = DecisionRecord(
        decision_id=decision_id,
        status="approved",
        action=str(decision.get("action", "TRANSFER")),
        sku=str(decision.get("sku", "")),
        payload=decision,
        actor=actor,
        timestamp=now_iso(),
        outbox_file=file_path,
        outbox_row=row_num,
    )
    upsert(rec)
    return {
        "decision_id": decision_id,
        "approved": True,
        "outbox_file": file_path,
        "outbox_row": row_num,
    }


@router.post("/decision/{decision_id}/reject")
def reject_decision(decision_id: str, actor: str = "demo-user", reason: str = "") -> dict:
    existing = get(decision_id)
    payload = existing.payload if existing else {"reason": reason}
    payload["reject_reason"] = reason
    rec = DecisionRecord(
        decision_id=decision_id,
        status="rejected",
        action=existing.action if existing else "UNKNOWN",
        sku=existing.sku if existing else "",
        payload=payload,
        actor=actor,
        timestamp=now_iso(),
    )
    upsert(rec)
    return {"decision_id": decision_id, "rejected": True}


@router.post("/decision/{decision_id}/snooze")
def snooze_decision(decision_id: str, actor: str = "demo-user") -> dict:
    existing = get(decision_id)
    rec = DecisionRecord(
        decision_id=decision_id,
        status="snoozed",
        action=existing.action if existing else "UNKNOWN",
        sku=existing.sku if existing else "",
        payload=existing.payload if existing else {},
        actor=actor,
        timestamp=now_iso(),
    )
    upsert(rec)
    return {"decision_id": decision_id, "snoozed": True}
