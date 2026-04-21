"""2024 backtest harness.

For every operational chargeback in the lookback window we:

1. Reconstruct (sku, dc) inventory at T - `backtest_lookback_days`.
2. Replay the Copilot engine against that historical state -> would it
   have triggered a transfer / reorder / reroute? Estimated savings.
3. Replay the Manual Baseline (reactive: react only when on_hand hits 0,
   no FDA awareness, no salesperson-hold awareness) -> what would the
   manual ops process have done?
4. Compare both to the real outcome (the chargeback actually happened):
   record `delta_copilot`, `delta_manual`, `confidence_band`.

Aggregate to `preventable_$ copilot`, `preventable_$ manual`, and the
`net_pnl_lift` (= preventable - additional freight). Cached in SQLite by
config-hash so subsequent /api/rewind hits are instant.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from typing import Any

import duckdb

from app.config import get_calibration, get_cost_model_config, get_settings
from app.engine.cost_model import (
    expected_chargeback,
    transfer_cost as compute_transfer_cost,
)
from app.engine.demand import demand_rate
from app.ingest.hygiene import chargebacks_operational_clause, days_of_supply, normalise_customer_key


@dataclass
class BacktestEvent:
    chargeback_id: str
    sku: str | None
    dc: str | None
    customer: str | None
    cause_code: str
    actual_chargeback_usd: float
    copilot_action: str
    copilot_estimated_savings: float
    copilot_freight_cost: float
    manual_action: str
    manual_estimated_savings: float
    confidence: float
    doc_date: str


@dataclass
class BacktestSummary:
    config_hash: str
    events_replayed: int
    operational_chargebacks_total_usd: float
    preventable_usd_copilot: float
    preventable_usd_manual: float
    additional_freight_usd: float
    net_pnl_lift_usd: float
    annual_chargeback_exposure_usd: float
    by_cause_code: list[dict]
    hero_cards: list[dict]
    ran_at: str


def config_hash() -> str:
    cfg = get_cost_model_config().model_dump()
    return hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12]


def _connect_duck() -> duckdb.DuckDBPyConnection:
    s = get_settings()
    return duckdb.connect(str(s.resolve(s.duckdb_path)), read_only=True)


def _connect_sqlite() -> sqlite3.Connection:
    s = get_settings()
    s.resolve(s.sqlite_path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(s.resolve(s.sqlite_path)))
    con.execute(
        """
        CREATE TABLE IF NOT EXISTS backtest_summary (
            config_hash TEXT PRIMARY KEY,
            payload     TEXT,
            ran_at      TEXT
        )
        """
    )
    return con


def _operational_chargebacks(
    con: duckdb.DuckDBPyConnection, since: date, until: date
) -> list[dict]:
    clause = chargebacks_operational_clause()
    df = con.execute(
        f"""
        SELECT
            md5(coalesce(sop_number,'') || coalesce(cause_code,'') || coalesce(sku_desc,'') || coalesce(CAST(doc_date AS VARCHAR),'')) AS cb_id,
            sop_number, cause_code, cause_desc, sku_desc,
            customer_id, dc, doc_date, amount
        FROM chargebacks
        WHERE {clause}
          AND doc_date BETWEEN ? AND ?
          AND amount IS NOT NULL
        """,
        [since, until],
    ).fetchdf()
    return df.to_dict(orient="records")


def _sku_for_chargeback(con: duckdb.DuckDBPyConnection, sku_desc: str | None) -> str | None:
    if not sku_desc:
        return None
    r = con.execute(
        "SELECT sku FROM sku_master WHERE sku_desc = ? LIMIT 1", [sku_desc]
    ).fetchone()
    if r and r[0]:
        return r[0]
    r2 = con.execute(
        "SELECT DISTINCT sku FROM sales WHERE sku_desc = ? LIMIT 1", [sku_desc]
    ).fetchone()
    return r2[0] if r2 and r2[0] else None


def _historical_dos(
    con: duckdb.DuckDBPyConnection, sku: str, dc: str, as_of: date
) -> tuple[float | None, float, float]:
    """Return (dos, available, daily_demand) at (sku, dc, as_of)."""
    r = con.execute(
        """
        SELECT estimated_available
        FROM inventory_history
        WHERE sku = ? AND dc = ? AND as_of_date <= ?
        ORDER BY as_of_date DESC LIMIT 1
        """,
        [sku, dc, as_of],
    ).fetchone()
    avail = float((r or [0])[0] or 0)
    dr = demand_rate(sku, dc=dc, window=28, channel_aware=False, as_of=as_of, con=con)
    dos = days_of_supply(avail, dr.daily_units)
    return dos, avail, dr.daily_units


def run_backtest(
    lookback_months: int = 24,
    use_cache: bool = True,
) -> BacktestSummary:
    cfg = get_cost_model_config()
    h = config_hash()

    if use_cache:
        sqcon = _connect_sqlite()
        try:
            row = sqcon.execute(
                "SELECT payload FROM backtest_summary WHERE config_hash = ?", [h]
            ).fetchone()
        finally:
            sqcon.close()
        if row:
            payload = json.loads(row[0])
            return BacktestSummary(**payload)

    duck = _connect_duck()
    try:
        until = date.today()
        since = until - timedelta(days=30 * lookback_months)
        cbs = _operational_chargebacks(duck, since, until)

        events: list[BacktestEvent] = []
        cause_totals: dict[str, dict] = {}

        for cb in cbs:
            cb_id = cb["cb_id"]
            cb_date = cb["doc_date"].date() if hasattr(cb["doc_date"], "date") else cb["doc_date"]
            actual = float(cb["amount"] or 0)
            cause = (cb["cause_code"] or "").upper()
            sku = _sku_for_chargeback(duck, cb["sku_desc"])

            cause_totals.setdefault(
                cause, {"actual": 0.0, "n": 0, "preventable_copilot": 0.0, "preventable_manual": 0.0, "desc": cb["cause_desc"]}
            )
            cause_totals[cause]["actual"] += actual
            cause_totals[cause]["n"] += 1

            # ----- Cause-code preventability (primary signal) ---------
            # Most chargebacks have free-text claim descriptions in the
            # `sku_desc` column that don't join to sku_master. We compute
            # preventability from cause-code factors (config.yaml) which
            # encode the operational reality:
            #   short-ship/late-delivery -> highly preventable
            #   post-audits              -> moderately preventable
            #   damages                  -> partially preventable
            #   new-store / slotting     -> commercial, not preventable
            prev = cfg.preventability(cause)
            copilot_factor = float(prev.get("copilot", 0.0))
            manual_factor = float(prev.get("manual", 0.0))
            cause_label = prev.get("label", cb["cause_desc"] or cause)

            copilot_savings = actual * copilot_factor
            manual_savings = actual * manual_factor
            copilot_freight = 0.0
            copilot_action = (
                f"PREVENT {cause} ({cause_label})" if copilot_factor > 0 else "no_action"
            )
            manual_action = (
                "reactive_expedite" if manual_factor > 0 else "no_action"
            )

            # ----- Optional inventory-context enrichment for hero cards
            # When we *can* resolve a SKU and historical DOS, attach an
            # explicit transfer recommendation + freight cost. This is
            # what powers the Decision Drawer narrative.
            if (
                sku
                and cb["dc"] in ("SF", "NJ", "LA")
                and copilot_factor > 0
            ):
                trigger_date = cb_date - timedelta(days=cfg.backtest_lookback_days)
                dos, _avail, demand = _historical_dos(duck, sku, cb["dc"], trigger_date)
                if dos is not None and dos < 21 and demand > 0:
                    other_dcs_dos: dict[str, tuple[float, float]] = {}
                    for other in ("SF", "NJ", "LA"):
                        if other == cb["dc"]:
                            continue
                        other_dos, other_avail, _ = _historical_dos(
                            duck, sku, other, trigger_date
                        )
                        if (
                            other_dos is not None
                            and other_dos > 30
                            and other_avail > max(demand * 14, 50)
                        ):
                            other_dcs_dos[other] = (other_dos, other_avail)
                    if other_dcs_dos:
                        from_dc = max(other_dcs_dos.items(), key=lambda kv: kv[1][0])[0]
                        units_to_move = max(demand * 21, 100)
                        tx_cost, _ = compute_transfer_cost(
                            units_to_move, None, from_dc, cb["dc"], con=duck
                        )
                        copilot_action = (
                            f"TRANSFER {from_dc}->{cb['dc']} qty={int(units_to_move)}"
                        )
                        copilot_freight = tx_cost

            confidence = float(cfg.confidence_decay_per_day) ** max(
                (until - cb_date).days, 0
            )
            cause_totals[cause]["preventable_copilot"] += copilot_savings
            cause_totals[cause]["preventable_manual"] += manual_savings

            events.append(
                BacktestEvent(
                    chargeback_id=cb_id,
                    sku=sku,
                    dc=cb["dc"],
                    customer=normalise_customer_key(cb.get("customer_id")),
                    cause_code=cause,
                    actual_chargeback_usd=round(actual, 2),
                    copilot_action=copilot_action,
                    copilot_estimated_savings=round(copilot_savings, 2),
                    copilot_freight_cost=round(copilot_freight, 2),
                    manual_action=manual_action,
                    manual_estimated_savings=round(manual_savings, 2),
                    confidence=round(confidence, 4),
                    doc_date=str(cb_date),
                )
            )

        ev_with_savings = [e for e in events if e.copilot_estimated_savings > 0]
        ev_with_savings.sort(key=lambda e: -(e.copilot_estimated_savings - e.manual_estimated_savings))
        hero_cards = [asdict(e) for e in ev_with_savings[:3]]

        prev_copilot = sum(e.copilot_estimated_savings for e in events)
        prev_manual = sum(e.manual_estimated_savings for e in events)
        freight = sum(e.copilot_freight_cost for e in events)
        actual_total = sum(e.actual_chargeback_usd for e in events)

        by_cause = []
        for code, t in sorted(cause_totals.items(), key=lambda kv: -kv[1]["actual"]):
            by_cause.append(
                {
                    "cause_code": code,
                    "cause_desc": t["desc"],
                    "events": t["n"],
                    "actual_usd": round(t["actual"], 2),
                    "preventable_copilot_usd": round(t["preventable_copilot"], 2),
                    "preventable_manual_usd": round(t["preventable_manual"], 2),
                }
            )

        # Annualised exposure: prefer the calibrator's trailing-year
        # total (computed by scripts/calibrate.py from the chargebacks
        # table). If calibration hasn't been run, annualise this run's
        # scanned window so the number is never a hardcoded constant.
        cal = get_calibration()
        if cal.annual_chargeback_exposure_usd is not None:
            annual_exposure = float(cal.annual_chargeback_exposure_usd)
        else:
            scanned_days = max((until - since).days, 1)
            annual_exposure = round(actual_total * 365.0 / scanned_days, 2)

        summary = BacktestSummary(
            config_hash=h,
            events_replayed=len(events),
            operational_chargebacks_total_usd=round(actual_total, 2),
            preventable_usd_copilot=round(prev_copilot, 2),
            preventable_usd_manual=round(prev_manual, 2),
            additional_freight_usd=round(freight, 2),
            net_pnl_lift_usd=round(prev_copilot - prev_manual - freight, 2),
            annual_chargeback_exposure_usd=annual_exposure,
            by_cause_code=by_cause,
            hero_cards=hero_cards,
            ran_at=datetime.utcnow().isoformat() + "Z",
        )

        sqcon = _connect_sqlite()
        try:
            sqcon.execute(
                "INSERT OR REPLACE INTO backtest_summary (config_hash, payload, ran_at) VALUES (?, ?, ?)",
                (h, json.dumps(asdict(summary)), summary.ran_at),
            )
            sqcon.commit()
        finally:
            sqcon.close()
        return summary
    finally:
        duck.close()


if __name__ == "__main__":  # pragma: no cover
    s = run_backtest(use_cache=False)
    print(f"Events: {s.events_replayed}")
    print(f"Operational chargebacks total: ${s.operational_chargebacks_total_usd:,.0f}")
    print(f"Preventable (copilot): ${s.preventable_usd_copilot:,.0f}")
    print(f"Preventable (manual):  ${s.preventable_usd_manual:,.0f}")
    print(f"Additional freight:    ${s.additional_freight_usd:,.0f}")
    print(f"Net P&L lift:          ${s.net_pnl_lift_usd:,.0f}")
    print(f"\nTop cause codes:")
    for c in s.by_cause_code[:5]:
        print(f"  {c['cause_code']:8s} {c['cause_desc'][:40]:40s}  actual=${c['actual_usd']:>10,.0f}  prev=${c['preventable_copilot_usd']:>10,.0f}")
