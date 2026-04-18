"""Health and data-freshness endpoint."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
from fastapi import APIRouter

from app.config import get_settings

router = APIRouter()


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    duckdb_path = settings.resolve(settings.duckdb_path)

    tables: dict[str, int] = {}
    warnings_count: int | None = None
    last_ingest: str | None = None

    if duckdb_path.exists():
        try:
            con = duckdb.connect(str(duckdb_path), read_only=True)
            try:
                rows = con.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = 'main'"
                ).fetchall()
                for (name,) in rows:
                    cnt = con.execute(
                        f'SELECT count(*) FROM "{name}"'  # noqa: S608
                    ).fetchone()
                    tables[name] = int(cnt[0]) if cnt else 0
                if "ingest_warnings" in tables:
                    w = con.execute(
                        "SELECT count(*) FROM ingest_warnings"
                    ).fetchone()
                    warnings_count = int(w[0]) if w else 0
                if "ingest_log" in tables:
                    r = con.execute(
                        "SELECT max(ingested_at) FROM ingest_log"
                    ).fetchone()
                    if r and r[0]:
                        last_ingest = str(r[0])
            finally:
                con.close()
        except Exception as exc:  # noqa: BLE001
            return {
                "status": "degraded",
                "error": f"duckdb error: {exc}",
                "data_freshness": None,
                "tables": {},
            }

    inbox_dir: Path = settings.resolve(settings.inbox_dir)
    inbox_files = sorted(p.name for p in inbox_dir.glob("*") if p.is_file() or p.is_symlink())

    try:
        from app.agent.runner import status as runner_status
        agent = runner_status()
    except Exception as exc:  # noqa: BLE001
        agent = {"vertex_available": False, "vertex_error": str(exc)}

    return {
        "status": "ok",
        "service": "pop-fulfillment-copilot",
        "version": "0.1.0",
        "data_freshness": last_ingest,
        "duckdb_present": duckdb_path.exists(),
        "tables": tables,
        "warnings_count": warnings_count,
        "inbox_files": inbox_files,
        "agent": agent,
        "checked_at": datetime.utcnow().isoformat() + "Z",
    }
