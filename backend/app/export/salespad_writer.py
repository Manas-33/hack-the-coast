"""Outbox writers - file-in / file-out, no API calls into PoP's ERP.

Each approve action appends a row to the relevant Excel workbook in
`/outbox`. The file shape mirrors what a PoP ops planner would paste
into Cavallo SalesPad / Microsoft Dynamics GP, which is the project
brief's required deployment posture (on-prem ERP, no cloud writebacks).

Files:
- transfers_pending.xlsx       -> internal DC->DC transfers
- draft_pos.xlsx               -> draft purchase orders
- reroute_recommendations.xlsx -> in-flight PO reroutes
- daily_brief.xlsx             -> the morning brief snapshot

We use openpyxl rather than pandas for incremental row appends so the
audit trail is preserved across multiple approves in the same day.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook, load_workbook

from app.config import get_settings


KIND_FILES = {
    "TRANSFER": "transfers_pending.xlsx",
    "REORDER": "draft_pos.xlsx",
    "REROUTE": "reroute_recommendations.xlsx",
    "BRIEF": "daily_brief.xlsx",
}

_SHEET = "rows"


def _outbox_path(filename: str) -> Path:
    s = get_settings()
    p = s.resolve(s.outbox_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p / filename


def _open_or_create(path: Path, headers: list[str]) -> Workbook:
    if path.exists():
        return load_workbook(path)
    wb = Workbook()
    ws = wb.active
    ws.title = _SHEET
    ws.append(headers)
    wb.save(path)
    return wb


def append_decision_row(
    kind: str, decision: dict, actor: str = "demo-user"
) -> tuple[str, int]:
    """Append a row to the right outbox file. Returns (file, row_number)."""
    filename = KIND_FILES.get(kind.upper(), "transfers_pending.xlsx")
    path = _outbox_path(filename)

    headers = [
        "approved_at_utc", "actor", "decision_id", "kind", "sku",
        "from_dc", "to_dc", "qty", "pallets",
        "risk_score", "expected_savings_usd", "transfer_cost_usd",
        "one_liner", "rationale",
    ]
    wb = _open_or_create(path, headers)
    ws = wb[_SHEET]
    cb = decision.get("cost_breakdown") or {}
    row = [
        datetime.now(timezone.utc).isoformat(),
        actor,
        decision.get("decision_id") or decision.get("id"),
        kind.upper(),
        decision.get("sku"),
        decision.get("from_dc"),
        decision.get("to_dc"),
        decision.get("qty"),
        decision.get("pallets"),
        decision.get("risk_score"),
        cb.get("savings"),
        cb.get("transfer"),
        decision.get("one_liner"),
        decision.get("rationale"),
    ]
    ws.append(row)
    wb.save(path)
    return (str(path), ws.max_row)


def write_daily_brief(rows: list[dict]) -> str:
    path = _outbox_path("daily_brief.xlsx")
    if path.exists():
        path.unlink()
    headers = [
        "ts_utc", "decision_id", "action", "severity", "sku",
        "from_dc", "to_dc", "qty", "risk_score",
        "expected_savings_usd", "one_liner",
    ]
    wb = _open_or_create(path, headers)
    ws = wb[_SHEET]
    for d in rows:
        cb = d.get("cost_breakdown") or {}
        ws.append(
            [
                datetime.now(timezone.utc).isoformat(),
                d.get("decision_id"),
                d.get("action"),
                d.get("severity"),
                d.get("sku"),
                d.get("from_dc"),
                d.get("to_dc"),
                d.get("qty"),
                d.get("risk_score"),
                cb.get("savings"),
                d.get("one_liner"),
            ]
        )
    wb.save(path)
    return str(path)
