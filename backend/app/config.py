"""Application configuration.

Three layers, applied in order:

1. Runtime/env settings (paths, ports, model name) are loaded from `.env`
   via `Settings`.
2. Decision-engine cost-model parameters live in `config.yaml` so we can
   tune the backtest live without code edits. They are loaded via
   `CostModelConfig.load()`.
3. `state/calibrated.json` — written by `scripts/calibrate.py` — overlays
   data-derived values (penalty-per-cause averages, annual exposure,
   unit-cost fallback, per-customer revenue + OTIF) on top of the yaml
   defaults. When present it takes precedence; when absent the yaml
   policy values hold.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = BACKEND_ROOT.parent

load_dotenv(BACKEND_ROOT / ".env", override=True)


class Settings(BaseModel):
    """Runtime settings sourced from environment variables."""

    google_application_credentials: str = Field(
        default_factory=lambda: os.environ.get(
            "GOOGLE_APPLICATION_CREDENTIALS", "./secrets/vertex-sa.json"
        )
    )
    vertex_project: str = Field(
        default_factory=lambda: os.environ.get("VERTEX_PROJECT", "")
    )
    vertex_location: str = Field(
        default_factory=lambda: os.environ.get("VERTEX_LOCATION", "us-central1")
    )
    gemini_model: str = Field(
        default_factory=lambda: os.environ.get("GEMINI_MODEL", "gemini-3.1-pro-preview")
    )

    inbox_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("INBOX_DIR", "../inbox"))
    )
    outbox_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("OUTBOX_DIR", "../outbox"))
    )
    state_dir: Path = Field(
        default_factory=lambda: Path(os.environ.get("STATE_DIR", "../state"))
    )
    duckdb_path: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("DUCKDB_PATH", "../state/copilot.duckdb")
        )
    )
    sqlite_path: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("SQLITE_PATH", "../state/copilot.sqlite")
        )
    )
    decisions_log: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("DECISIONS_LOG", "../state/decisions.jsonl")
        )
    )
    llm_cache_dir: Path = Field(
        default_factory=lambda: Path(
            os.environ.get("LLM_CACHE_DIR", "../state/llm_cache")
        )
    )

    api_host: str = Field(
        default_factory=lambda: os.environ.get("API_HOST", "127.0.0.1")
    )
    api_port: int = Field(
        default_factory=lambda: int(os.environ.get("API_PORT", "8001"))
    )

    llm_offline_mode: bool = Field(
        default_factory=lambda: os.environ.get("LLM_OFFLINE_MODE", "false").lower()
        == "true"
    )

    def resolve(self, p: Path) -> Path:
        """Resolve a relative path against BACKEND_ROOT."""
        if p.is_absolute():
            return p
        return (BACKEND_ROOT / p).resolve()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


class CostModelConfig(BaseModel):
    """Tunable parameters for the decision engine + backtest.

    Loaded from `backend/config.yaml`. Surface every value used in the API
    response payload so the UI can show it on hover.
    """

    penalty_avg_by_cause: dict[str, float] = Field(
        default_factory=lambda: {
            "CRED11-F": 850.0,    # Penalty - Shipping Related
            "CRED11-O": 400.0,    # Penalty - Compliance Related
            "CRED12":   1425.0,   # Post-audits Claim
            "CRED18":   1860.0,   # Freight Allowance/Deduction
            "CRED08":   260.0,    # Damages return
            "CRED13":   740.0,    # Distributor charges
        }
    )
    penalty_overrides_by_customer: dict[str, dict[str, float]] = Field(
        default_factory=dict
    )
    transfer_cost_multiplier: float = 1.0
    handling_cost_per_pallet: float = 25.0
    otif_weight: float = 1.0
    otif_drop_per_miss: float = 0.4
    otif_revenue_at_risk_pct: float = 0.03
    otif_decay_factor: float = 0.7
    window_miss_default_prob: float = 0.35
    window_penalty: float = 600.0
    backtest_lookback_days: int = 14
    confidence_decay_per_day: float = 0.995
    risk_score_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "dos": 0.35,
            "demand": 0.20,
            "orders_in_window": 0.15,
            "history": 0.20,
            "otif": 0.10,
        }
    )

    # OTIF thresholds per major customer (anonymized prefix). Values are
    # external-benchmark-derived; documented on /limitations.
    otif_thresholds: dict[str, float] = Field(
        default_factory=lambda: {
            "WALMART": 95.0,
            "COSTCO": 98.0,
            "SPROUTS": 96.0,
            "WHOLEFOODS": 95.0,
            "KEHE": 96.0,
            "UNFI": 96.0,
        }
    )

    tpr_cause_codes: list[str] = Field(
        default_factory=lambda: [
            "CRED01", "CRED02", "CRED03", "CRED04", "CRED05",
            "CRED06", "CRED07", "CRED09", "CRED10", "CRED10-D",
            "CRED15", "CRED17", "CRED19", "CRED20",
            "CRED-COM", "CRED-DIS", "CRED-PRO",
            "TPR", "MARKDOWN", "PROMO",
        ]
    )

    cause_preventability: dict[str, dict[str, Any]] = Field(
        default_factory=lambda: {
            "CRED11-F": {"copilot": 0.65, "manual": 0.10, "label": "Shipping penalty"},
            "CRED11-O": {"copilot": 0.50, "manual": 0.10, "label": "Compliance penalty"},
            "CRED12":   {"copilot": 0.35, "manual": 0.10, "label": "Post-audit (delivery window)"},
            "CRED18":   {"copilot": 0.40, "manual": 0.10, "label": "Freight allowance / deduction"},
            "CRED-SDT": {"copilot": 0.60, "manual": 0.10, "label": "Short-dated items"},
            "CRED08":   {"copilot": 0.10, "manual": 0.02, "label": "Damages return"},
            "CRED-DMG": {"copilot": 0.10, "manual": 0.02, "label": "Damages"},
            "CRED13":   {"copilot": 0.15, "manual": 0.05, "label": "Distributor charges"},
            "CRED21":   {"copilot": 0.10, "manual": 0.02, "label": "Repacking / bagging"},
            "default":  {"copilot": 0.00, "manual": 0.00, "label": "Commercial / non-operational"},
        }
    )

    def preventability(self, cause_code: str | None) -> dict[str, Any]:
        code = (cause_code or "").strip().upper() or "default"
        if code in self.cause_preventability:
            return self.cause_preventability[code]
        return self.cause_preventability.get(
            "default",
            {"copilot": 0.00, "manual": 0.00, "label": "Commercial / non-operational"},
        )

    @classmethod
    def load(cls, path: Path | None = None) -> "CostModelConfig":
        path = path or (BACKEND_ROOT / "config.yaml")
        data: dict[str, Any] = {}
        if path.exists():
            data = yaml.safe_load(path.read_text()) or {}

        # Overlay calibrated (data-derived) values on top of the yaml
        # defaults. Only the fields the calibrator actually computes are
        # overridden; the rest (OTIF thresholds, risk weights, freight
        # multipliers) stay as yaml policy.
        cal = _load_calibration_payload()
        if cal:
            penalty_cal = cal.get("penalty_avg_by_cause") or {}
            if penalty_cal:
                # Merge: calibration wins per-key, yaml fills gaps.
                merged = dict(data.get("penalty_avg_by_cause") or {})
                merged.update(penalty_cal)
                data["penalty_avg_by_cause"] = merged
            if cal.get("window_penalty") is not None:
                data["window_penalty"] = float(cal["window_penalty"])
            prev_cal = cal.get("cause_preventability") or {}
            if prev_cal:
                merged_prev = dict(data.get("cause_preventability") or {})
                for cause, info in prev_cal.items():
                    if not isinstance(info, dict):
                        continue
                    existing = dict(merged_prev.get(cause, {}))
                    # Preserve yaml label when calibrator couldn't
                    # resolve a descriptive one (sometimes cause_desc
                    # is blank in the raw data).
                    label = info.get("label") or existing.get("label") or cause
                    merged_prev[cause] = {
                        "copilot": float(info.get("copilot", 0.0)),
                        "manual": float(info.get("manual", 0.0)),
                        "label": label,
                    }
                data["cause_preventability"] = merged_prev

        return cls(**data)


class Calibration(BaseModel):
    """Payload of data-derived values from `scripts/calibrate.py`."""

    generated_at: str = ""
    rows_scanned: dict[str, int] = Field(default_factory=dict)
    penalty_avg_by_cause: dict[str, float] = Field(default_factory=dict)
    window_penalty: float | None = None
    unit_cost_fallback_usd: float | None = None
    annual_chargeback_exposure_usd: float | None = None
    customer_profiles: dict[str, dict[str, float]] = Field(default_factory=dict)
    global_customer_profile: dict[str, float] = Field(default_factory=dict)
    cause_preventability: dict[str, dict[str, Any]] = Field(default_factory=dict)

    def profile_for(self, customer_id: str | None) -> dict[str, float]:
        """Return the best-available customer profile.

        Falls back to the global median profile when the customer isn't
        in the calibration index, so downstream cost-model math always
        has well-defined inputs.
        """
        if customer_id and customer_id in self.customer_profiles:
            return self.customer_profiles[customer_id]
        return dict(self.global_customer_profile)


def _calibration_path() -> Path:
    """Resolve the state/calibrated.json path using runtime settings."""
    s = get_settings()
    return s.resolve(s.state_dir) / "calibrated.json"


def _load_calibration_payload() -> dict[str, Any] | None:
    path = _calibration_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=1)
def get_calibration() -> Calibration:
    """Return the on-disk calibration payload, or an empty Calibration.

    Keep this cached — it's hit on every decision drawer and backtest.
    Re-run `python -m scripts.calibrate` + restart the backend to
    refresh.
    """
    payload = _load_calibration_payload()
    if not payload:
        return Calibration()
    try:
        return Calibration(**payload)
    except Exception:  # noqa: BLE001
        return Calibration()


@lru_cache(maxsize=1)
def get_cost_model_config() -> CostModelConfig:
    return CostModelConfig.load()
