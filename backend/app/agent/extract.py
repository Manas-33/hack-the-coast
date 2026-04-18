"""LLM extraction over unstructured ops text.

Two surfaces are extracted once at ingest time and persisted to DuckDB:

1. `import_shipments.Remarks` -> structured FDA / customs / shelf-life
   columns, written to `import_shipments_extracted`.
2. `transfer_requests.notes` -> structured urgency / reason / requested
   action, written to `transfer_requests_extracted`.

We use Vertex AI gemini-3.1-pro-preview with a strict JSON schema and
fall back to keyword heuristics when Vertex isn't available so the
demo always has *some* signal to feed the agent. The keyword
extractor is also what we ship by default in the file repo so the
backtest & inbox always render with no GCP dependency.

Run:
    python -m app.agent.extract --table import_shipments
    python -m app.agent.extract --all
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import duckdb
import pandas as pd

from app.agent import cache as agent_cache
from app.config import get_settings


URGENCY_LEVELS = ("none", "low", "medium", "high")


@dataclass
class ImportRemarkExtract:
    fda_hold: bool
    customs_hold: bool
    oos_flag: bool
    shelf_life_urgency: str
    urgency_text: str
    method: str  # "llm" | "keyword"


@dataclass
class TransferNoteExtract:
    urgency: str  # none | low | medium | high
    reason: str  # short label e.g. "stockout_imminent" | "hot_promo" | "low_dos"
    requested_action: str
    target_dc: str | None
    method: str


# ---------------------------------------------------------------------------
# Keyword heuristics (always available fallback)
# ---------------------------------------------------------------------------


_FDA_PAT = re.compile(r"\b(fda|food\s*and\s*drug)\b", re.I)
_HOLD_PAT = re.compile(r"\b(hold|pending|exam|inspection)\b", re.I)
_CUSTOMS_PAT = re.compile(r"\b(customs|cbp|importer|broker|entry|isf|hbl|mbl)\b", re.I)
_OOS_PAT = re.compile(r"\b(out[\s-]*of[\s-]*stock|oos|stock[\s-]*out|short)\b", re.I)
_URGENCY_PAT = re.compile(r"\b(urgent|asap|critical|emergency|rush|expedite|priority)\b", re.I)
_SHELF_PAT = re.compile(r"\b(shelf[\s-]*life|expir|short[\s-]*dated|near[\s-]*expir)\b", re.I)


def _safe_text(v: Any) -> str:
    if v is None:
        return ""
    try:
        if isinstance(v, float):
            import math
            if math.isnan(v):
                return ""
        return str(v).strip()
    except Exception:  # noqa: BLE001
        return ""


def keyword_extract_import(remarks: str | None) -> ImportRemarkExtract:
    text = _safe_text(remarks)
    fda = bool(_FDA_PAT.search(text)) and bool(_HOLD_PAT.search(text))
    customs = bool(_CUSTOMS_PAT.search(text)) and bool(_HOLD_PAT.search(text))
    oos = bool(_OOS_PAT.search(text))
    urgency = "high" if _URGENCY_PAT.search(text) else "low" if _SHELF_PAT.search(text) else "none"
    return ImportRemarkExtract(
        fda_hold=fda,
        customs_hold=customs,
        oos_flag=oos,
        shelf_life_urgency=urgency,
        urgency_text=text[:280],
        method="keyword",
    )


def keyword_extract_transfer(note: str | None) -> TransferNoteExtract:
    text = _safe_text(note)
    urgency = (
        "high"
        if _URGENCY_PAT.search(text)
        else "medium"
        if _OOS_PAT.search(text)
        else "low"
        if text
        else "none"
    )
    if _OOS_PAT.search(text):
        reason = "stockout_imminent"
    elif re.search(r"\b(promo|tpr|ad)\b", text, re.I):
        reason = "promo_lift"
    elif re.search(r"\b(replen|rebal|low|cover)\b", text, re.I):
        reason = "low_dos"
    else:
        reason = "other"
    target_match = re.search(r"\b(SF|NJ|LA|San\s*Francisco|New\s*Jersey|Los\s*Angeles)\b", text, re.I)
    target = None
    if target_match:
        token = target_match.group(1).upper().replace(" ", "")
        target = {"SANFRANCISCO": "SF", "NEWJERSEY": "NJ", "LOSANGELES": "LA"}.get(
            token, token if token in ("SF", "NJ", "LA") else None
        )
    return TransferNoteExtract(
        urgency=urgency,
        reason=reason,
        requested_action="transfer",
        target_dc=target,
        method="keyword",
    )


# ---------------------------------------------------------------------------
# LLM extraction (cached)
# ---------------------------------------------------------------------------


def _llm_extract_one(prompt: str, schema_hint: str) -> dict | None:
    """Call Vertex AI for a single record. Returns parsed JSON or None."""
    from app.agent.runner import _GENERATIVE_MODEL, _VERTEX_AVAILABLE  # lazy

    if not _VERTEX_AVAILABLE:
        return None
    try:
        from vertexai.generative_models import GenerationConfig

        resp = _GENERATIVE_MODEL.generate_content(  # type: ignore[union-attr]
            [
                "You extract structured fields from messy operational notes. "
                "Return ONLY a JSON object matching this schema, no markdown, "
                "no commentary.\n\n" + schema_hint,
                prompt,
            ],
            generation_config=GenerationConfig(
                temperature=0.0,
                max_output_tokens=256,
                response_mime_type="application/json",
            ),
        )
        return json.loads(resp.text)
    except Exception:  # noqa: BLE001
        return None


def llm_extract_import(remarks: str | None) -> ImportRemarkExtract:
    text = _safe_text(remarks)
    if not text:
        return ImportRemarkExtract(False, False, False, "none", "", "keyword")
    key = agent_cache.make_key({"kind": "extract_import", "h": hashlib.md5(text.encode()).hexdigest()})

    def _go() -> dict:
        schema = (
            '{"fda_hold": bool, "customs_hold": bool, "oos_flag": bool, '
            '"shelf_life_urgency": "none|low|medium|high", '
            '"urgency_text": "1-line summary"}'
        )
        out = _llm_extract_one(f"Remarks: {text}", schema)
        if out is None:
            return {**keyword_extract_import(text).__dict__}
        return {
            "fda_hold": bool(out.get("fda_hold", False)),
            "customs_hold": bool(out.get("customs_hold", False)),
            "oos_flag": bool(out.get("oos_flag", False)),
            "shelf_life_urgency": str(out.get("shelf_life_urgency", "none")),
            "urgency_text": str(out.get("urgency_text", text[:280])),
            "method": "llm",
        }

    payload = agent_cache.cached_call(key, _go)
    return ImportRemarkExtract(
        fda_hold=bool(payload.get("fda_hold", False)),
        customs_hold=bool(payload.get("customs_hold", False)),
        oos_flag=bool(payload.get("oos_flag", False)),
        shelf_life_urgency=str(payload.get("shelf_life_urgency", "none")),
        urgency_text=str(payload.get("urgency_text", text[:280])),
        method=str(payload.get("method", "keyword")),
    )


def llm_extract_transfer(note: str | None) -> TransferNoteExtract:
    text = _safe_text(note)
    if not text:
        return TransferNoteExtract("none", "other", "none", None, "keyword")
    key = agent_cache.make_key({"kind": "extract_transfer", "h": hashlib.md5(text.encode()).hexdigest()})

    def _go() -> dict:
        schema = (
            '{"urgency": "none|low|medium|high", '
            '"reason": "stockout_imminent|low_dos|promo_lift|other", '
            '"requested_action": "transfer|reorder|expedite|other", '
            '"target_dc": "SF|NJ|LA|null"}'
        )
        out = _llm_extract_one(f"Transfer-request note: {text}", schema)
        if out is None:
            return {**keyword_extract_transfer(text).__dict__}
        return {
            "urgency": str(out.get("urgency", "low")),
            "reason": str(out.get("reason", "other")),
            "requested_action": str(out.get("requested_action", "transfer")),
            "target_dc": (out.get("target_dc") or None),
            "method": "llm",
        }

    payload = agent_cache.cached_call(key, _go)
    return TransferNoteExtract(
        urgency=str(payload.get("urgency", "low")),
        reason=str(payload.get("reason", "other")),
        requested_action=str(payload.get("requested_action", "transfer")),
        target_dc=payload.get("target_dc"),
        method=str(payload.get("method", "keyword")),
    )


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


def _connect_rw() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)))


def materialise_import_extracts(use_llm: bool = False) -> dict:
    con = _connect_rw()
    try:
        tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
        if "import_shipments" not in tables:
            return {"status": "skipped", "reason": "no import_shipments table"}
        cols = {c.column_name for c in con.execute("DESCRIBE import_shipments").fetchdf().itertuples()}
        remark_col = next((c for c in ["remarks", "remark", "notes", "comments"] if c in cols), None)
        po_col = next((c for c in ["po_number", "po", "order_no"] if c in cols), None)
        if not remark_col:
            return {"status": "skipped", "reason": "no remarks column"}
        df = con.execute(
            f"SELECT {po_col + ', ' if po_col else ''}{remark_col} FROM import_shipments"
        ).fetchdf()
        rows: list[dict] = []
        t0 = time.time()
        for r in df.itertuples():
            text = getattr(r, remark_col)
            ext = (
                llm_extract_import(text) if use_llm else keyword_extract_import(text)
            )
            po_val = getattr(r, po_col) if po_col else None
            rows.append(
                {
                    "po_number": _safe_text(po_val) or None,
                    "remarks": _safe_text(text)[:500],
                    "fda_hold": ext.fda_hold,
                    "customs_hold": ext.customs_hold,
                    "oos_flag": ext.oos_flag,
                    "shelf_life_urgency": ext.shelf_life_urgency,
                    "urgency_text": ext.urgency_text,
                    "method": ext.method,
                }
            )
        out_df = pd.DataFrame(rows)
        con.register("_extract_in", out_df)
        con.execute("CREATE OR REPLACE TABLE import_shipments_extracted AS SELECT * FROM _extract_in")
        con.unregister("_extract_in")
        return {
            "status": "ok",
            "rows": len(rows),
            "with_fda_hold": sum(1 for r in rows if r["fda_hold"]),
            "with_customs_hold": sum(1 for r in rows if r["customs_hold"]),
            "elapsed_ms": round((time.time() - t0) * 1000, 1),
            "method": "llm" if use_llm else "keyword",
        }
    finally:
        con.close()


def materialise_transfer_extracts(use_llm: bool = False) -> dict:
    con = _connect_rw()
    try:
        tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
        if "transfer_requests" not in tables:
            return {"status": "skipped", "reason": "no transfer_requests table"}
        cols = {c.column_name for c in con.execute("DESCRIBE transfer_requests").fetchdf().itertuples()}
        note_col = next((c for c in ["notes", "note", "remarks", "comments", "reason"] if c in cols), None)
        sku_col = "sku" if "sku" in cols else None
        if not note_col:
            return {"status": "skipped", "reason": "no notes column"}
        df = con.execute(
            f"SELECT {sku_col + ', ' if sku_col else ''}{note_col} FROM transfer_requests"
        ).fetchdf()
        rows: list[dict] = []
        t0 = time.time()
        for r in df.itertuples():
            text = getattr(r, note_col)
            ext = (
                llm_extract_transfer(text) if use_llm else keyword_extract_transfer(text)
            )
            sku_val = getattr(r, sku_col) if sku_col else None
            rows.append(
                {
                    "sku": _safe_text(sku_val) or None,
                    "note": _safe_text(text)[:500],
                    "urgency": ext.urgency,
                    "reason": ext.reason,
                    "requested_action": ext.requested_action,
                    "target_dc": ext.target_dc,
                    "method": ext.method,
                }
            )
        out_df = pd.DataFrame(rows)
        con.register("_extract_in", out_df)
        con.execute(
            "CREATE OR REPLACE TABLE transfer_requests_extracted AS SELECT * FROM _extract_in"
        )
        con.unregister("_extract_in")
        return {
            "status": "ok",
            "rows": len(rows),
            "high_urgency": sum(1 for r in rows if r["urgency"] == "high"),
            "elapsed_ms": round((time.time() - t0) * 1000, 1),
            "method": "llm" if use_llm else "keyword",
        }
    finally:
        con.close()


def materialise_all(use_llm: bool = False) -> dict:
    return {
        "import": materialise_import_extracts(use_llm=use_llm),
        "transfer": materialise_transfer_extracts(use_llm=use_llm),
    }


def _cli() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--table", choices=["import_shipments", "transfer_requests"])
    ap.add_argument("--llm", action="store_true", help="use Vertex (otherwise keyword)")
    args = ap.parse_args()
    if args.all or not args.table:
        print(json.dumps(materialise_all(use_llm=args.llm), indent=2, default=str))
    elif args.table == "import_shipments":
        print(json.dumps(materialise_import_extracts(use_llm=args.llm), indent=2))
    elif args.table == "transfer_requests":
        print(json.dumps(materialise_transfer_extracts(use_llm=args.llm), indent=2))


if __name__ == "__main__":  # pragma: no cover
    _cli()
