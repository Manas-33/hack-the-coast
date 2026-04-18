"""Mutable decision state: SQLite for status, JSONL for audit.

Every approve/reject/snooze writes:
- a row in `decisions` (SQLite) for current state
- a line in `decisions.jsonl` (append-only) for forensic replay

This is the file-in/file-out audit trail PoP needs to defend any decision.
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings


@dataclass
class DecisionRecord:
    decision_id: str
    status: str
    action: str
    sku: str
    payload: dict
    actor: str
    timestamp: str
    outbox_file: str | None = None
    outbox_row: int | None = None


def _connect() -> sqlite3.Connection:
    s = get_settings()
    p = s.resolve(s.sqlite_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(p))
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS decisions (
            decision_id TEXT PRIMARY KEY,
            status      TEXT,
            action      TEXT,
            sku         TEXT,
            payload     TEXT,
            actor       TEXT,
            updated_at  TEXT,
            outbox_file TEXT,
            outbox_row  INTEGER
        )
        """
    )
    return con


def append_audit(rec: DecisionRecord) -> None:
    s = get_settings()
    p = s.resolve(s.decisions_log)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(rec)) + "\n")


def upsert(rec: DecisionRecord) -> None:
    con = _connect()
    try:
        con.execute(
            """
            INSERT OR REPLACE INTO decisions
                (decision_id, status, action, sku, payload, actor, updated_at, outbox_file, outbox_row)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                rec.decision_id,
                rec.status,
                rec.action,
                rec.sku,
                json.dumps(rec.payload),
                rec.actor,
                rec.timestamp,
                rec.outbox_file,
                rec.outbox_row,
            ),
        )
        con.commit()
    finally:
        con.close()
    append_audit(rec)


def get(decision_id: str) -> DecisionRecord | None:
    con = _connect()
    try:
        r = con.execute(
            "SELECT decision_id, status, action, sku, payload, actor, updated_at, outbox_file, outbox_row "
            "FROM decisions WHERE decision_id = ?",
            [decision_id],
        ).fetchone()
        if not r:
            return None
        return DecisionRecord(
            decision_id=r[0],
            status=r[1],
            action=r[2],
            sku=r[3],
            payload=json.loads(r[4] or "{}"),
            actor=r[5],
            timestamp=r[6],
            outbox_file=r[7],
            outbox_row=r[8],
        )
    finally:
        con.close()


def status_map() -> dict[str, str]:
    con = _connect()
    try:
        rows = con.execute("SELECT decision_id, status FROM decisions").fetchall()
        return {d_id: status for d_id, status in rows}
    finally:
        con.close()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
