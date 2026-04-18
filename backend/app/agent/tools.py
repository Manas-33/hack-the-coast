"""Tier-1 curated tool functions exposed to the LLM agent.

These are the only callable surfaces the model is allowed to invoke when
producing a Decision Drawer recommendation. Each one is a thin, typed
wrapper over DuckDB or the engine; every return value is JSON-friendly so
the trace renders cleanly in the UI.

Design rules:
- Read-only against DuckDB. Mutations go through the explicit
  `draft_*` tools that write to the decision store, never through the
  agent loop directly.
- Every tool returns `{...domain fields..., "_inputs": {...}, "_method": "..."}`
  so the UI can show "how we got this number" on hover.
- Numeric outputs are always rounded to 4 decimals so the JSON cache is
  stable (small floating-point jitter blows the cache otherwise).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import duckdb

from app.config import get_settings
from app.engine.cost_model import (
    expected_chargeback,
    transfer_cost as compute_transfer_cost,
)
from app.engine.demand import demand_rate
from app.engine.holds import detect_hidden_inventory
from app.engine.imbalance import detect_imbalances
from app.engine.inbound import detect_reroutes
from app.engine.otif import estimate_customer_otif
from app.ingest.hygiene import (
    chargebacks_operational_clause,
    days_of_supply,
    lead_time_p95,
    normalise_customer_key,
)


# ---------------------------------------------------------------------------
# Connection helpers
# ---------------------------------------------------------------------------


def _connect() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def _round_dict(d: dict, digits: int = 4) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, float):
            out[k] = round(v, digits)
        elif isinstance(v, dict):
            out[k] = _round_dict(v, digits)
        else:
            out[k] = v
    return out


# ---------------------------------------------------------------------------
# Inventory + holds
# ---------------------------------------------------------------------------


def get_available_inventory(sku: str, dc: str | None = None) -> dict:
    con = _connect()
    try:
        if dc:
            r = con.execute(
                """
                SELECT sku, dc, on_hand, available, (on_hand - available) AS holds
                FROM inventory_snapshot WHERE sku = ? AND dc = ?
                """,
                [sku, dc],
            ).fetchone()
            if not r:
                return {"sku": sku, "dc": dc, "available": 0.0, "_method": "no_row"}
            return {
                "sku": r[0],
                "dc": r[1],
                "on_hand": float(r[2] or 0),
                "available": float(r[3] or 0),
                "allocated_holds": float(r[4] or 0),
                "_method": "inventory_snapshot.available",
            }
        df = con.execute(
            "SELECT dc, on_hand, available FROM inventory_snapshot WHERE sku = ?",
            [sku],
        ).fetchdf()
        return {
            "sku": sku,
            "rows": df.to_dict(orient="records"),
            "_method": "inventory_snapshot.available",
        }
    finally:
        con.close()


def get_open_holds(sku: str | None = None) -> dict:
    con = _connect()
    try:
        summary, items = detect_hidden_inventory(con=con)
        if sku:
            items = [h for h in items if h.sku == sku]
        return {
            "summary": summary,
            "items": [
                {
                    "sku": h.sku,
                    "dc": h.dc,
                    "on_hand": h.on_hand,
                    "available": h.available,
                    "holds": h.allocated_holds,
                    "holds_pct": h.holds_pct,
                    "value_usd": h.estimated_value_usd,
                }
                for h in items[:20]
            ],
            "_method": "(on_hand - available) per inventory_snapshot",
        }
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Demand
# ---------------------------------------------------------------------------


def get_demand_rate(
    sku: str, dc: str | None = None, window: int = 28, channel_aware: bool = True
) -> dict:
    con = _connect()
    try:
        dr = demand_rate(
            sku, dc=dc, window=window, channel_aware=channel_aware, con=con
        )
        return _round_dict(
            {
                "sku": sku,
                "dc": dc,
                "window_days": window,
                "channel_aware": channel_aware,
                "daily_units": dr.daily_units,
                "method": dr.method,
                "spike_multiplier": dr.spike_multiplier,
                "sample_days": dr.sample_days,
                "_method": dr.method,
            }
        )
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Open POs / inbound
# ---------------------------------------------------------------------------


def get_open_pos(sku: str | None = None) -> dict:
    con = _connect()
    try:
        where = "WHERE po_number IS NOT NULL"
        params: list[Any] = []
        if sku:
            where += " AND sku = ?"
            params.append(sku)
        df = con.execute(
            f"""
            SELECT po_number, sku, sku_desc,
                   sum(coalesce(qty_shipped, qty_invoiced, 0)) AS qty,
                   max(dc) AS bound_dc,
                   max(promised_ship) AS promised,
                   max(receipt_date) AS receipt,
                   max(vendor_id) AS vendor_id
            FROM po_history {where}
            GROUP BY po_number, sku, sku_desc
            HAVING max(receipt_date) IS NULL
            ORDER BY promised
            LIMIT 100
            """,
            params,
        ).fetchdf()
        return {
            "open_pos": df.astype(str).to_dict(orient="records"),
            "count": int(len(df)),
            "_method": "po_history WHERE receipt_date IS NULL",
        }
    finally:
        con.close()


def check_inbound_fda_holds(po_number: str | None = None) -> dict:
    """Return FDA / customs hold status for an inbound PO.

    Reads from the LLM-extracted `import_shipments_extracted` table when
    available; otherwise falls back to keyword scan over the raw Remarks
    column so the demo still has a real signal even if extraction hasn't
    been pre-run.
    """
    con = _connect()
    try:
        tables = [r[0] for r in con.execute("SHOW TABLES").fetchall()]
        if "import_shipments_extracted" in tables:
            where = ""
            params: list[Any] = []
            if po_number:
                where = "WHERE po_number = ?"
                params.append(po_number)
            df = con.execute(
                f"SELECT * FROM import_shipments_extracted {where} LIMIT 50", params
            ).fetchdf()
            return {
                "rows": df.astype(str).to_dict(orient="records"),
                "_method": "LLM-extracted Remarks (import_shipments_extracted)",
            }
        if "import_shipments" not in tables:
            return {"rows": [], "_method": "no_import_shipments_table"}
        df = con.execute(
            """
            SELECT *
            FROM import_shipments
            WHERE lower(coalesce(remarks, '')) LIKE '%fda%'
               OR lower(coalesce(remarks, '')) LIKE '%hold%'
               OR lower(coalesce(remarks, '')) LIKE '%customs%'
            LIMIT 50
            """
        ).fetchdf()
        return {
            "rows": df.astype(str).to_dict(orient="records"),
            "_method": "keyword-scan over import_shipments.remarks",
        }
    finally:
        con.close()


def check_reroute_feasibility(po_number: str, target_dc: str) -> dict:
    con = _connect()
    try:
        po = con.execute(
            """
            SELECT po_number, sku, sku_desc, dc, sum(coalesce(qty_shipped, qty_invoiced, 0)) AS qty,
                   max(promised_ship) AS promised, max(receipt_date) AS receipt
            FROM po_history WHERE po_number = ? GROUP BY 1,2,3,4
            """,
            [po_number],
        ).fetchone()
        if not po:
            return {"po_number": po_number, "feasible": False, "_method": "po_not_found"}
        sku = po[1]
        original_dc = po[3]
        if original_dc == target_dc:
            return {"po_number": po_number, "feasible": False, "_method": "same_dc"}
        dr = demand_rate(sku, dc=target_dc, window=90, channel_aware=True, con=con)
        avail = con.execute(
            "SELECT available FROM inventory_snapshot WHERE sku = ? AND dc = ?",
            [sku, target_dc],
        ).fetchone()
        avail = float((avail or [0])[0] or 0)
        target_dos = days_of_supply(avail, dr.daily_units)
        return _round_dict(
            {
                "po_number": po_number,
                "sku": sku,
                "qty": float(po[4] or 0),
                "from_dc": original_dc,
                "target_dc": target_dc,
                "target_dc_current_dos": target_dos,
                "target_dc_daily_demand": dr.daily_units,
                "feasible": True,
                "_method": "po_history + inventory_snapshot",
            }
        )
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Customer / OTIF / chargebacks
# ---------------------------------------------------------------------------


def get_customer_delivery_window(customer: str) -> dict:
    """Return the major-customer delivery-window window (days) policy.

    PoP brief: Walmart, Costco, Target, etc. enforce strict windows.
    These come from the brief and config; surfaced as a lookup so the
    model can reason about whether a transfer would land in time.
    """
    key = normalise_customer_key(customer)
    windows = {
        "WALMART": 2,
        "COSTCO": 2,
        "TARGET": 3,
        "SPROUTS": 3,
        "WHOLEFOODS": 3,
        "KEHE": 4,
        "UNFI": 4,
        "KROGER": 3,
    }
    return {
        "customer_key": key,
        "delivery_window_days": windows.get(key, 5),
        "_method": "brief-derived major-customer policy",
    }


def get_customer_otif_score(customer: str | None = None, days: int = 90) -> dict:
    from dataclasses import asdict
    con = _connect()
    try:
        rows = estimate_customer_otif(
            customer_key=normalise_customer_key(customer) if customer else None,
            lookback_days=days, con=con,
        )
        return {
            "days": days,
            "customers": [asdict(r) for r in rows],
            "_method": "sales x chargebacks OTIF estimator",
        }
    finally:
        con.close()


def get_customer_chargeback_history(
    customer: str | None = None,
    cause_code: str | None = None,
    since_days: int = 365,
) -> dict:
    con = _connect()
    try:
        clause = chargebacks_operational_clause()
        where = [clause, f"doc_date >= CURRENT_DATE - INTERVAL '{int(since_days)}' DAY"]
        params: list[Any] = []
        if customer:
            where.append("upper(customer_id) LIKE ?")
            params.append(f"%{normalise_customer_key(customer).upper()}%")
        if cause_code:
            where.append("upper(cause_code) = ?")
            params.append(cause_code.upper())
        df = con.execute(
            f"""
            SELECT cause_code, cause_desc, count(*) n, sum(amount) total_usd,
                   avg(amount) avg_usd
            FROM chargebacks WHERE {' AND '.join(where)}
            GROUP BY cause_code, cause_desc
            ORDER BY total_usd DESC
            LIMIT 20
            """,
            params,
        ).fetchdf()
        return {
            "rows": df.to_dict(orient="records"),
            "_method": f"chargebacks WHERE operational AND last {since_days}d",
        }
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Cost model
# ---------------------------------------------------------------------------


def estimate_transfer_cost(
    from_dc: str, to_dc: str, units: float, units_per_pallet: float | None = None
) -> dict:
    con = _connect()
    try:
        cost, components = compute_transfer_cost(
            units=units, units_per_pallet=units_per_pallet,
            from_dc=from_dc, to_dc=to_dc, con=con,
        )
        return _round_dict(
            {
                "from_dc": from_dc,
                "to_dc": to_dc,
                "units": float(units),
                "units_per_pallet": units_per_pallet,
                "transfer_cost_usd": cost,
                "components": components,
                "_method": "freight_rates per-pallet + handling",
            }
        )
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Aggregate views
# ---------------------------------------------------------------------------


def top_chargebacks_by(
    dimension: str = "cause_code", n: int = 10, since_days: int = 365,
    exclude_tprs: bool = True,
) -> dict:
    con = _connect()
    valid = {"cause_code", "customer_id", "dc", "salesperson_id"}
    if dimension not in valid:
        return {"error": f"dimension must be one of {sorted(valid)}", "rows": []}
    where = [f"doc_date >= CURRENT_DATE - INTERVAL '{int(since_days)}' DAY"]
    if exclude_tprs:
        where.append(chargebacks_operational_clause())
    try:
        df = con.execute(
            f"""
            SELECT {dimension} AS bucket, count(*) AS n, sum(amount) AS total_usd
            FROM chargebacks
            WHERE {' AND '.join(where)}
            GROUP BY bucket
            ORDER BY total_usd DESC NULLS LAST
            LIMIT {int(n)}
            """
        ).fetchdf()
        return {
            "dimension": dimension,
            "rows": df.to_dict(orient="records"),
            "_method": "chargebacks aggregate",
        }
    finally:
        con.close()


def sku_history(sku: str, dc: str | None = None, window_days: int = 90) -> dict:
    con = _connect()
    try:
        where = ["sku = ?"]
        params: list[Any] = [sku]
        if dc:
            where.append("dc = ?")
            params.append(dc)
        df = con.execute(
            f"""
            SELECT date_trunc('week', doc_date) week,
                   sum(coalesce(qty_base, quantity, 0)) units,
                   sum(coalesce(ext_price, 0)) revenue_usd,
                   count(DISTINCT sop_number) orders
            FROM sales WHERE {' AND '.join(where)}
              AND doc_date >= CURRENT_DATE - INTERVAL '{int(window_days)}' DAY
            GROUP BY week ORDER BY week
            """,
            params,
        ).fetchdf()
        return {
            "sku": sku, "dc": dc, "window_days": window_days,
            "weekly": df.astype(str).to_dict(orient="records"),
            "_method": "sales weekly aggregate",
        }
    finally:
        con.close()


def imbalances_today(severity_threshold: float | None = None) -> dict:
    con = _connect()
    try:
        decisions = detect_imbalances(con=con, severity_threshold=severity_threshold)
        return {
            "count": len(decisions),
            "decisions": [
                {
                    "id": d.decision_id,
                    "action": d.action,
                    "severity": d.severity,
                    "sku": d.sku,
                    "from_dc": d.from_dc,
                    "to_dc": d.to_dc,
                    "qty": d.qty,
                    "risk_score": d.risk_score,
                    "one_liner": d.one_liner,
                }
                for d in decisions[:20]
            ],
            "_method": "engine.detect_imbalances",
        }
    finally:
        con.close()


def compare_dcs(sku: str, as_of: str | None = None) -> dict:
    con = _connect()
    try:
        out = []
        for dc in ("SF", "NJ", "LA"):
            avail = con.execute(
                "SELECT available FROM inventory_snapshot WHERE sku = ? AND dc = ?",
                [sku, dc],
            ).fetchone()
            avail = float((avail or [0])[0] or 0)
            dr = demand_rate(sku, dc=dc, window=90, channel_aware=True, con=con)
            out.append(
                {
                    "dc": dc,
                    "available": avail,
                    "daily_demand": round(dr.daily_units, 2),
                    "dos": round(days_of_supply(avail, dr.daily_units) or 0, 2),
                }
            )
        return {"sku": sku, "rows": out, "_method": "inventory_snapshot + demand_rate"}
    finally:
        con.close()


def get_lead_time(vendor_id: str | None = None, sku: str | None = None) -> dict:
    con = _connect()
    try:
        mean, p95, n = lead_time_p95(con, vendor_id=vendor_id, sku=sku)
        return _round_dict(
            {
                "vendor_id": vendor_id,
                "sku": sku,
                "mean_days": mean,
                "p95_days": p95,
                "n_observations": n,
                "_method": "po_history (receipt_date - po_date)",
            }
        )
    finally:
        con.close()


def get_inbound_reroutes() -> dict:
    con = _connect()
    try:
        pos, recs = detect_reroutes(con=con)
        return {
            "open_pos": len(pos),
            "reroutes": [
                {
                    "po_number": r.po_number,
                    "sku": r.sku,
                    "qty": r.qty,
                    "from_dc": r.from_dc,
                    "to_dc": r.to_dc,
                    "bound_dc_dos": r.bound_dc_dos,
                    "target_dc_dos": r.target_dc_dos,
                    "one_liner": r.one_liner,
                }
                for r in recs[:20]
            ],
            "_method": "engine.detect_reroutes",
        }
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Tool registry
# ---------------------------------------------------------------------------


TOOL_REGISTRY: dict[str, dict] = {
    "get_available_inventory": {
        "fn": get_available_inventory,
        "description": "Return on_hand, available, and salesperson holds for a SKU at a DC (or all DCs). available = on_hand - allocated_holds.",
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string"},
                "dc": {"type": "string", "description": "SF | NJ | LA"},
            },
            "required": ["sku"],
        },
    },
    "get_open_holds": {
        "fn": get_open_holds,
        "description": "Return SKUs with salesperson holds (Hidden Inventory). Optionally filter by SKU.",
        "parameters": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
        },
    },
    "get_demand_rate": {
        "fn": get_demand_rate,
        "description": "Channel-aware daily demand rate for a SKU at a DC. Uses spike-aware logic for Asian Ethnic and Croston-style for eCom.",
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string"},
                "dc": {"type": "string"},
                "window": {"type": "integer", "default": 28},
                "channel_aware": {"type": "boolean", "default": True},
            },
            "required": ["sku"],
        },
    },
    "get_open_pos": {
        "fn": get_open_pos,
        "description": "Return open purchase orders (receipt_date IS NULL).",
        "parameters": {
            "type": "object",
            "properties": {"sku": {"type": "string"}},
        },
    },
    "check_inbound_fda_holds": {
        "fn": check_inbound_fda_holds,
        "description": "Return FDA/customs hold status for an inbound PO using LLM-extracted Remarks (or keyword fallback).",
        "parameters": {
            "type": "object",
            "properties": {"po_number": {"type": "string"}},
        },
    },
    "check_reroute_feasibility": {
        "fn": check_reroute_feasibility,
        "description": "Estimate whether an inbound PO can be diverted to a different DC.",
        "parameters": {
            "type": "object",
            "properties": {
                "po_number": {"type": "string"},
                "target_dc": {"type": "string"},
            },
            "required": ["po_number", "target_dc"],
        },
    },
    "get_customer_delivery_window": {
        "fn": get_customer_delivery_window,
        "description": "Return the delivery-window policy (days) for a major customer.",
        "parameters": {
            "type": "object",
            "properties": {"customer": {"type": "string"}},
            "required": ["customer"],
        },
    },
    "get_customer_otif_score": {
        "fn": get_customer_otif_score,
        "description": "Return estimated OTIF score for a customer (or all major customers).",
        "parameters": {
            "type": "object",
            "properties": {
                "customer": {"type": "string"},
                "days": {"type": "integer", "default": 90},
            },
        },
    },
    "get_customer_chargeback_history": {
        "fn": get_customer_chargeback_history,
        "description": "Aggregated operational chargebacks for a customer (TPRs excluded).",
        "parameters": {
            "type": "object",
            "properties": {
                "customer": {"type": "string"},
                "cause_code": {"type": "string"},
                "since_days": {"type": "integer", "default": 365},
            },
        },
    },
    "estimate_transfer_cost": {
        "fn": estimate_transfer_cost,
        "description": "Per-pallet freight + handling cost for a transfer between DCs.",
        "parameters": {
            "type": "object",
            "properties": {
                "from_dc": {"type": "string"},
                "to_dc": {"type": "string"},
                "units": {"type": "number"},
                "units_per_pallet": {"type": "number"},
            },
            "required": ["from_dc", "to_dc", "units"],
        },
    },
    "top_chargebacks_by": {
        "fn": top_chargebacks_by,
        "description": "Top operational chargebacks aggregated by dimension (cause_code | customer_id | dc | salesperson_id).",
        "parameters": {
            "type": "object",
            "properties": {
                "dimension": {"type": "string", "default": "cause_code"},
                "n": {"type": "integer", "default": 10},
                "since_days": {"type": "integer", "default": 365},
                "exclude_tprs": {"type": "boolean", "default": True},
            },
        },
    },
    "sku_history": {
        "fn": sku_history,
        "description": "Weekly sales aggregate for a SKU.",
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string"},
                "dc": {"type": "string"},
                "window_days": {"type": "integer", "default": 90},
            },
            "required": ["sku"],
        },
    },
    "imbalances_today": {
        "fn": imbalances_today,
        "description": "Return today's ranked imbalance/transfer/reorder decisions.",
        "parameters": {
            "type": "object",
            "properties": {
                "severity_threshold": {"type": "number"},
            },
        },
    },
    "compare_dcs": {
        "fn": compare_dcs,
        "description": "Side-by-side available + demand + DOS for a SKU across SF / NJ / LA.",
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string"},
                "as_of": {"type": "string"},
            },
            "required": ["sku"],
        },
    },
    "get_lead_time": {
        "fn": get_lead_time,
        "description": "Mean and p95 lead time (days) from po_history; filter by vendor_id and/or sku.",
        "parameters": {
            "type": "object",
            "properties": {
                "vendor_id": {"type": "string"},
                "sku": {"type": "string"},
            },
        },
    },
    "get_inbound_reroutes": {
        "fn": get_inbound_reroutes,
        "description": "Return open POs that should be rerouted to a hungrier DC.",
        "parameters": {"type": "object", "properties": {}},
    },
}


def call_tool(name: str, args: dict[str, Any] | None = None) -> dict:
    """Execute a tool by name with kwargs. Used by the runner loop."""
    args = args or {}
    spec = TOOL_REGISTRY.get(name)
    if not spec:
        return {"error": f"unknown tool: {name}", "_available": list(TOOL_REGISTRY)}
    try:
        return spec["fn"](**args)
    except TypeError as e:
        return {"error": f"bad arguments to {name}: {e}", "_args": args}
    except Exception as e:  # noqa: BLE001 - last-resort guard inside agent
        return {"error": f"{name} raised: {type(e).__name__}: {e}", "_args": args}


def tool_specs_for_vertex() -> list[dict]:
    """Return tool specs in Vertex AI FunctionDeclaration JSON shape."""
    out = []
    for name, spec in TOOL_REGISTRY.items():
        out.append(
            {
                "name": name,
                "description": spec["description"],
                "parameters": spec["parameters"],
            }
        )
    return out
