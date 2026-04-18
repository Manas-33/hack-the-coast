"""Resolve PoP source-file column names to canonical names via schema.yaml.

PoP exports come from people, not pipelines: the Inventory Snapshot uses
sheet names to encode DC, the Import Shipment Status workbook has 40+
year-suffixed sheets, and the Transfer Requests workbook uses lane-based
sheet names with header rows buried under freeform text. This module
returns small dataclasses that downstream loaders use to slice the right
sheets, find the header row, and rename to canonical names.

Aliases are case-insensitive and whitespace-tolerant. Unmatched optional
columns are reported via `MissingColumn` and surfaced in the
`ingest_warnings` DuckDB table.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Iterable

import yaml

from app.config import BACKEND_ROOT


@dataclass
class FileSpec:
    name: str
    source: str
    format: str
    aliases: dict[str, list[str]]
    sheet: str | None = None
    sheet_pattern: str | None = None
    sheet_to_dc: dict[str, str] = field(default_factory=dict)
    header_scan_rows: int = 1


@dataclass
class SchemaIndex:
    files: dict[str, FileSpec]
    location_codes: dict[str, str]
    ship_dcs: list[str]
    channel_policy: dict[str, str]
    spike_window_days: int
    spike_baseline_days: int


@dataclass
class MissingColumn:
    file: str
    canonical: str
    tried: list[str]


def _norm(s: object) -> str:
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s).strip().lower())


@lru_cache(maxsize=1)
def load_schema(path: Path | None = None) -> SchemaIndex:
    p = path or (BACKEND_ROOT / "schema.yaml")
    raw = yaml.safe_load(p.read_text())

    files: dict[str, FileSpec] = {}
    for name, meta in (raw.get("files") or {}).items():
        files[name] = FileSpec(
            name=name,
            source=meta["source"],
            format=meta["format"],
            aliases={k: list(v) for k, v in (meta.get("aliases") or {}).items()},
            sheet=meta.get("sheet"),
            sheet_pattern=meta.get("sheet_pattern"),
            sheet_to_dc=meta.get("sheet_to_dc", {}) or {},
            header_scan_rows=int(meta.get("header_scan_rows", 1)),
        )
    return SchemaIndex(
        files=files,
        location_codes={str(k): v for k, v in (raw.get("location_codes") or {}).items()},
        ship_dcs=list(raw.get("ship_dcs") or ["SF", "NJ", "LA"]),
        channel_policy=raw.get("channel_policy") or {},
        spike_window_days=int(raw.get("spike_window_days", 7)),
        spike_baseline_days=int(raw.get("spike_baseline_days", 28)),
    )


def build_rename_map(
    spec: FileSpec, columns: Iterable[str]
) -> tuple[dict[str, str], list[MissingColumn]]:
    """Return (rename_map, missing) for the given source columns.

    `rename_map` maps source-column-name -> canonical-name. `missing`
    lists canonical columns that had no alias match.
    """
    norm_to_actual = {_norm(c): c for c in columns}
    rename: dict[str, str] = {}
    missing: list[MissingColumn] = []
    for canonical, candidates in spec.aliases.items():
        chosen: str | None = None
        for cand in candidates:
            actual = norm_to_actual.get(_norm(cand))
            if actual is not None:
                chosen = actual
                break
        if chosen is None:
            missing.append(
                MissingColumn(file=spec.name, canonical=canonical, tried=list(candidates))
            )
        else:
            rename[chosen] = canonical
    return rename, missing


def normalise_dc(value: object, location_codes: dict[str, str]) -> str | None:
    """Map a raw LOCNCODE / Location Code value to a canonical DC tag."""
    if value is None:
        return None
    s = re.sub(r"\s+", "", str(value)).strip()
    if not s:
        return None
    if s in location_codes:
        return location_codes[s]
    try:
        f = float(s)
        if float(f).is_integer():
            k = str(int(f))
            if k in location_codes:
                return location_codes[k]
        if str(f) in location_codes:
            return location_codes[str(f)]
    except (TypeError, ValueError):
        pass
    return s.upper()
