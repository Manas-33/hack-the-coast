"""Disk cache for LLM responses keyed by deterministic context hash.

Every Vertex AI call routes through `cached_call(key, fn)`. The cache
sits in `state/llm_cache/` so the demo is offline-safe: with Wi-Fi off,
the runner returns the last-good response. We also pre-warm the cache
in Phase 5 with the canned demo questions and the 3 hero Decision
Drawer traces so they always render in <100ms.

Cache values are JSON-encoded dicts. The runner stores a payload of:
{
  "recommendation": "...",
  "rationale": "...",
  "tool_trace": [{name, args, result, ms}, ...],
  "model": "gemini-3.1-pro-preview",
  "cached_at": "iso8601",
  "source": "live" | "cache" | "stub",
}
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.config import get_settings


def _cache_dir() -> Path:
    s = get_settings()
    p = s.resolve(s.llm_cache_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


def make_key(parts: dict[str, Any]) -> str:
    blob = json.dumps(parts, sort_keys=True, default=str).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def cache_path(key: str) -> Path:
    return _cache_dir() / f"{key}.json"


def cache_get(key: str) -> dict | None:
    p = cache_path(key)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())
    except Exception:  # noqa: BLE001
        return None


def cache_put(key: str, payload: dict) -> None:
    p = cache_path(key)
    payload = dict(payload)
    payload.setdefault("cached_at", datetime.now(timezone.utc).isoformat())
    p.write_text(json.dumps(payload, indent=2, default=str))


def cached_call(key: str, fn: Callable[[], dict]) -> dict:
    hit = cache_get(key)
    if hit is not None:
        hit["source"] = "cache"
        return hit
    payload = fn()
    payload["source"] = payload.get("source", "live")
    cache_put(key, payload)
    return payload
