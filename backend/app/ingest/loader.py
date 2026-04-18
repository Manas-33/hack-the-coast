"""Inbox -> DuckDB loader.

Idempotent: drop-and-replace tables on every run; archive prior versions
to /inbox/archive/<sha>/. Soft-fails: missing optional columns produce
rows in `ingest_warnings` rather than aborting. The eleven source files
land in their canonical tables; downstream phases query DuckDB only.

Run:
    python -m app.ingest.loader
"""
from __future__ import annotations

import hashlib
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

import duckdb
import openpyxl
import pandas as pd

from app.config import get_settings
from app.ingest.schema_resolver import (
    FileSpec,
    MissingColumn,
    SchemaIndex,
    build_rename_map,
    load_schema,
    normalise_dc,
)


def _sha8(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:8]


def _archive(inbox: Path, src: Path, sha: str) -> None:
    arch = inbox / "archive" / sha
    arch.mkdir(parents=True, exist_ok=True)
    target = arch / src.name
    if not target.exists():
        try:
            shutil.copy2(src, target)
        except Exception:
            pass


def _dedupe_columns(cols: list[str]) -> list[str]:
    """Append `_2`, `_3`, ... to repeated column names so pandas indexes uniquely."""
    seen: dict[str, int] = {}
    out: list[str] = []
    for c in cols:
        c = c if c else "col"
        if c in seen:
            seen[c] += 1
            out.append(f"{c}_{seen[c]}")
        else:
            seen[c] = 1
            out.append(c)
    return out


def _scan_header_row(ws, max_rows: int, alias_terms: set[str]) -> int:
    """Return 0-based index of the row that looks most like a header.

    A header is the row with the most alias hits within the first
    `max_rows` rows. If nothing matches we fall back to row 0.
    """
    best_idx, best_hits = 0, -1
    for i, row in enumerate(ws.iter_rows(values_only=True)):
        if i >= max_rows:
            break
        hits = sum(
            1
            for c in row
            if c is not None and re.sub(r"\s+", " ", str(c).strip().lower()) in alias_terms
        )
        if hits > best_hits:
            best_hits, best_idx = hits, i
    return best_idx


def _alias_terms(spec: FileSpec) -> set[str]:
    out: set[str] = set()
    for cands in spec.aliases.values():
        for c in cands:
            out.add(re.sub(r"\s+", " ", str(c).strip().lower()))
    return out


def _read_xlsx_sheet(
    path: Path, sheet: str, spec: FileSpec
) -> pd.DataFrame:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    if sheet not in wb.sheetnames:
        raise FileNotFoundError(f"sheet '{sheet}' not in {path.name}")
    ws = wb[sheet]
    header_idx = (
        _scan_header_row(ws, max_rows=spec.header_scan_rows, alias_terms=_alias_terms(spec))
        if spec.header_scan_rows > 1
        else 0
    )
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return pd.DataFrame()
    header = _dedupe_columns(
        [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(rows[header_idx])]
    )
    body = rows[header_idx + 1 :]
    df = pd.DataFrame(body, columns=header)
    df = df.dropna(how="all")
    df.columns = [str(c) for c in df.columns]
    df = df.loc[:, [c for c in df.columns if not str(c).startswith("col_")]]
    return df


def _read_xlsx_concat(
    path: Path, sheet_pattern: str, spec: FileSpec
) -> tuple[pd.DataFrame, list[str]]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    pattern = re.compile(sheet_pattern)
    frames: list[pd.DataFrame] = []
    skipped: list[str] = []
    for sname in wb.sheetnames:
        if not pattern.match(sname):
            continue
        try:
            ws = wb[sname]
            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                continue
            hdr_idx = _scan_header_row(
                ws, max_rows=spec.header_scan_rows, alias_terms=_alias_terms(spec)
            )
            header = _dedupe_columns(
                [
                    str(c).strip() if c is not None else f"col_{i}"
                    for i, c in enumerate(rows[hdr_idx])
                ]
            )
            body = rows[hdr_idx + 1 :]
            df = pd.DataFrame(body, columns=header).dropna(how="all")
            if df.empty:
                continue
            df = df.loc[:, [c for c in df.columns if not str(c).startswith("col_")]]
            df["source_sheet"] = sname
            frames.append(df)
        except Exception as exc:  # noqa: BLE001
            skipped.append(f"{sname}: {exc}")
    if not frames:
        return pd.DataFrame(), skipped
    combined = pd.concat(frames, ignore_index=True, sort=False)
    return combined, skipped


def _read_xlsx_freeform_blocks(
    path: Path, sheet_pattern: str, spec: FileSpec
) -> tuple[pd.DataFrame, list[str]]:
    """Walk transfer-requests sheets that contain blocks of (sku, qty, ...) rows.

    Sheet name encodes from-DC and to-DC, e.g. `SF-LA (1-3) Mon`.
    """
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    pattern = re.compile(sheet_pattern)
    out_rows: list[dict] = []
    skipped: list[str] = []
    alias_terms = _alias_terms(spec)
    for sname in wb.sheetnames:
        if not pattern.match(sname):
            continue
        m = re.match(r"^([A-Z]{2})-([A-Z]{2})", sname)
        from_dc, to_dc = (m.group(1), m.group(2)) if m else (None, None)
        ws = wb[sname]
        rows = list(ws.iter_rows(values_only=True))
        in_block = False
        block_header: list[str] = []
        col_idx: dict[str, int] = {}
        last_date_seen: object = None
        for r in rows:
            cells = list(r)
            normalised = [
                re.sub(r"\s+", " ", str(c).strip().lower()) if c is not None else ""
                for c in cells
            ]
            hits = sum(1 for n in normalised if n in alias_terms)
            if hits >= 2:
                block_header = [str(c).strip() if c is not None else "" for c in cells]
                col_idx = {h.lower(): i for i, h in enumerate(block_header) if h}
                in_block = True
                continue
            if in_block:
                if all(c in (None, "") for c in cells):
                    in_block = False
                    block_header = []
                    col_idx = {}
                    continue
                rec: dict = {"from_dc": from_dc, "to_dc": to_dc, "source_sheet": sname}
                for canonical, cands in spec.aliases.items():
                    for cand in cands:
                        idx = col_idx.get(str(cand).lower())
                        if idx is not None and idx < len(cells):
                            rec[canonical] = cells[idx]
                            break
                if rec.get("requested_date") is None and last_date_seen:
                    rec["requested_date"] = last_date_seen
                if rec.get("sku") not in (None, "", 0):
                    out_rows.append(rec)
            else:
                for c in cells:
                    if isinstance(c, datetime):
                        last_date_seen = c
                        break
    if not out_rows:
        return pd.DataFrame(), skipped
    return pd.DataFrame(out_rows), skipped


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False, dtype=str, keep_default_na=False, na_values=[""])


def _apply_renames_and_dc(
    df: pd.DataFrame,
    spec: FileSpec,
    schema: SchemaIndex,
) -> tuple[pd.DataFrame, list[MissingColumn]]:
    rename, missing = build_rename_map(spec, df.columns)
    df = df.rename(columns=rename)
    keep = [c for c in df.columns if c in spec.aliases or c in {"source_sheet", "from_dc", "to_dc", "dc"}]
    df = df.loc[:, keep] if keep else df
    if "dc" in df.columns:
        df["dc"] = df["dc"].map(lambda v: normalise_dc(v, schema.location_codes))
    if "from_dc" in df.columns:
        df["from_dc"] = df["from_dc"].map(lambda v: normalise_dc(v, schema.location_codes))
    if "to_dc" in df.columns:
        df["to_dc"] = df["to_dc"].map(lambda v: normalise_dc(v, schema.location_codes))
    return df, missing


def _coerce_dates(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for c in columns:
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def _coerce_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for c in columns:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def _load_inventory_snapshot(
    path: Path, spec: FileSpec, schema: SchemaIndex
) -> tuple[pd.DataFrame, list[MissingColumn]]:
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    frames: list[pd.DataFrame] = []
    missing: list[MissingColumn] = []
    for sname in wb.sheetnames:
        dc = spec.sheet_to_dc.get(sname)
        if not dc:
            continue
        ws = wb[sname]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        header = _dedupe_columns(
            [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(rows[0])]
        )
        body = rows[1:]
        df = pd.DataFrame(body, columns=header).dropna(how="all")
        if df.empty:
            continue
        df["dc"] = dc
        df, miss = _apply_renames_and_dc(df, spec, schema)
        frames.append(df)
        missing.extend(miss)
    out = pd.concat(frames, ignore_index=True, sort=False) if frames else pd.DataFrame()
    out = _coerce_numeric(out, ["available", "on_hand"])
    return out, missing


# ---------------------------------------------------------------------------
# Per-table coercion specs
# ---------------------------------------------------------------------------
DATE_COLS = {
    "sales": ["doc_date"],
    "chargebacks": ["doc_date"],
    "po_history": ["po_date", "required_date", "promised_ship", "receipt_date"],
    "transfer_history": ["doc_date"],
    "transfer_requests": ["requested_date"],
    "import_shipments": ["ship_date", "eta"],
    "freight_rates": ["shipped_date", "closed_date", "pick_complete"],
    "assembly_orders": ["doc_date"],
}

NUMERIC_COLS = {
    "sales": ["quantity", "qty_base", "ext_price", "ext_cost", "unit_price", "uom_price", "gross_profit", "margin_pct"],
    "chargebacks": ["amount"],
    "po_history": ["qty_shipped", "qty_invoiced", "unit_cost", "ext_cost"],
    "transfer_history": ["qty", "unit_cost", "ext_cost"],
    "transfer_requests": ["qty_requested"],
    "import_shipments": ["qty_cases", "qty_units"],
    "freight_rates": ["pallets", "quote", "cost_per_pallet", "days_to_pick"],
    "sku_master": ["case_pack", "cases_per_pallet", "shelf_life_mo", "lead_time_days", "moq"],
    "vendor_master": ["active_skus"],
    "assembly_orders": ["qty", "unit_cost", "ext_cost"],
}


def load_one(
    inbox: Path, spec: FileSpec, schema: SchemaIndex
) -> tuple[str, pd.DataFrame, list[MissingColumn], list[str]]:
    path = inbox / spec.source
    if not path.exists():
        return spec.name, pd.DataFrame(), [], [f"missing source file: {spec.source}"]
    try:
        _archive(inbox, path.resolve(), _sha8(path.resolve()))
    except Exception:
        pass

    skipped: list[str] = []
    if spec.format == "csv":
        raw = _read_csv(path)
        df, missing = _apply_renames_and_dc(raw, spec, schema)
    elif spec.format == "xlsx":
        raw = _read_xlsx_sheet(path, spec.sheet or "", spec)
        df, missing = _apply_renames_and_dc(raw, spec, schema)
    elif spec.format == "xlsx_multisheet":
        df, missing = _load_inventory_snapshot(path, spec, schema)
    elif spec.format == "xlsx_concat":
        raw, skipped = _read_xlsx_concat(path, spec.sheet_pattern or ".*", spec)
        if raw.empty:
            return spec.name, raw, [], skipped
        df, missing = _apply_renames_and_dc(raw, spec, schema)
    elif spec.format == "xlsx_freeform":
        raw, skipped = _read_xlsx_freeform_blocks(path, spec.sheet_pattern or ".*", spec)
        if raw.empty:
            return spec.name, raw, [], skipped
        df, missing = _apply_renames_and_dc(raw, spec, schema)
    else:
        return spec.name, pd.DataFrame(), [], [f"unknown format: {spec.format}"]

    df = _coerce_dates(df, DATE_COLS.get(spec.name, []))
    df = _coerce_numeric(df, NUMERIC_COLS.get(spec.name, []))
    return spec.name, df, missing, skipped


def write_table(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> int:
    if df is None or df.empty:
        con.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM (SELECT NULL) WHERE 1=0')
        return 0
    df = df.copy()
    df.columns = [str(c) for c in df.columns]
    con.register("__df", df)
    con.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM __df')
    con.unregister("__df")
    return int(con.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0])


def build_master_frame(con: duckdb.DuckDBPyConnection) -> None:
    """Create the `master_frame` view, keyed on (sku, dc, as_of_date).

    We expose `as_of_date = today()` for the live frame; the backtest
    materialises historical (sku, dc, as_of_date) frames in
    `inventory_history` and joins against this view's static columns.
    """
    has_inv = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name='inventory_snapshot'"
    ).fetchone()[0]
    has_sku = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name='sku_master'"
    ).fetchone()[0]
    has_vendor = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name='vendor_master'"
    ).fetchone()[0]
    if not has_inv:
        return

    sku_join = "LEFT JOIN sku_master sm ON sm.sku = inv.sku" if has_sku else ""
    vendor_join = "LEFT JOIN vendor_master vm ON vm.vendor_id = sm.manufacturer" if has_vendor and has_sku else ""

    con.execute(
        f"""
        CREATE OR REPLACE VIEW master_frame AS
        SELECT
            inv.sku,
            inv.dc,
            CURRENT_DATE AS as_of_date,
            inv.available,
            inv.on_hand,
            (inv.on_hand - inv.available) AS allocated_holds,
            { 'sm.sku_desc' if has_sku else 'inv.sku_desc' } AS sku_desc,
            { 'sm.cases_per_pallet' if has_sku else 'NULL' } AS cases_per_pallet,
            { 'sm.case_pack' if has_sku else 'NULL' } AS case_pack,
            { 'sm.lead_time_days' if has_sku else 'NULL' } AS lead_time_days,
            { 'sm.moq' if has_sku else 'NULL' } AS moq,
            { 'sm.shelf_life_mo' if has_sku else 'NULL' } AS shelf_life_mo
        FROM inventory_snapshot inv
        {sku_join}
        """
    )


def main() -> int:
    settings = get_settings()
    inbox = settings.resolve(settings.inbox_dir)
    duckdb_path = settings.resolve(settings.duckdb_path)
    duckdb_path.parent.mkdir(parents=True, exist_ok=True)

    schema = load_schema()
    con = duckdb.connect(str(duckdb_path))

    ingest_log: list[dict] = []
    warnings: list[dict] = []
    started = time.time()

    for name, spec in schema.files.items():
        t0 = time.time()
        tname, df, missing, skipped = load_one(inbox, spec, schema)
        rows = write_table(con, tname, df)
        elapsed_ms = int((time.time() - t0) * 1000)
        print(f"  {tname:24s}  rows={rows:>10,}  ms={elapsed_ms:>6}  missing={len(missing):>2}  skipped={len(skipped):>2}")
        ingest_log.append(
            {
                "table": tname,
                "rows": rows,
                "elapsed_ms": elapsed_ms,
                "ingested_at": datetime.now(timezone.utc).isoformat(),
                "source": spec.source,
            }
        )
        for m in missing:
            warnings.append(
                {"table": tname, "kind": "missing_column", "detail": f"{m.canonical} (tried: {','.join(m.tried)})"}
            )
        for s in skipped:
            warnings.append({"table": tname, "kind": "skipped", "detail": s})

    write_table(con, "ingest_log", pd.DataFrame(ingest_log))
    write_table(con, "ingest_warnings", pd.DataFrame(warnings))

    build_master_frame(con)
    con.close()
    print(
        f"\nDone in {time.time()-started:.1f}s. "
        f"DuckDB at {duckdb_path}. Warnings: {len(warnings)}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
