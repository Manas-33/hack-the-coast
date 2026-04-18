"""Excel / dispute-package export endpoints."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.config import get_settings
from app.engine.imbalance import detect_imbalances
from app.export.salespad_writer import _outbox_path, write_daily_brief


router = APIRouter()

VALID_KINDS = {"transfers", "draft_pos", "reroutes", "daily_brief"}
KIND_FILES = {
    "transfers": "transfers_pending.xlsx",
    "draft_pos": "draft_pos.xlsx",
    "reroutes": "reroute_recommendations.xlsx",
    "daily_brief": "daily_brief.xlsx",
}


@router.post("/export/{kind}")
def export(kind: str) -> dict:
    if kind not in VALID_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown export kind: {kind}")
    if kind == "daily_brief":
        rows = [asdict(d) for d in detect_imbalances()]
        path = write_daily_brief(rows)
        return {"kind": kind, "outbox_file": path, "rows_written": len(rows)}
    path = _outbox_path(KIND_FILES[kind])
    return {
        "kind": kind,
        "outbox_file": str(path) if path.exists() else None,
        "rows_written": _row_count(path),
    }


def _row_count(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True)
        ws = wb.active
        n = max(0, ws.max_row - 1)
        wb.close()
        return n
    except Exception:  # noqa: BLE001
        return 0


@router.get("/export/{kind}/file")
def download_export(kind: str) -> FileResponse:
    if kind not in VALID_KINDS:
        raise HTTPException(status_code=400, detail=f"unknown export kind: {kind}")
    path = _outbox_path(KIND_FILES[kind])
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"no file: {path}")
    return FileResponse(
        str(path),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=path.name,
    )


@router.post("/export/dispute/{chargeback_id}")
def export_dispute(chargeback_id: str) -> dict:
    """Write a dispute-package XLSX for a chargeback row.

    Phase 5 (cuttable) -- for now we stub the dispute generator and
    surface the path so the UI can show the action without 500ing.
    """
    s = get_settings()
    out = s.resolve(s.outbox_dir) / "dispute_packages"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"dispute_{chargeback_id}.xlsx"
    if not path.exists():
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "dispute"
        ws.append(["chargeback_id", "generated_at", "evidence_summary"])
        ws.append([chargeback_id, "<placeholder>", "Dispute package generator pending."])
        wb.save(path)
    return {"chargeback_id": chargeback_id, "outbox_file": str(path)}
