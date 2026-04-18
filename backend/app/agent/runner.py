"""Vertex AI gemini-3.1-pro-preview function-calling runner.

Auth is **service-account only** - we never call `genai.configure(api_key=...)`.
At module import we point the Vertex SDK at the SA JSON file via
`GOOGLE_APPLICATION_CREDENTIALS`. The SDK then uses ADC under the hood.

Runner responsibilities:
- Build a context pack for either a Decision (rich, structured) or an
  /ask question (free text).
- Loop: model emits tool calls -> we execute via `tools.call_tool` ->
  feed results back -> stop when model produces a final response.
- Returns `{ recommendation, rationale, tool_trace, source }`.
- Every call routes through `agent.cache.cached_call` so the demo is
  resilient to Wi-Fi loss and re-runs are fast.
- Offline mode (`LLM_OFFLINE_MODE=true` or missing SA file) skips the
  Vertex call and returns a deterministic stub built from the engine
  outputs directly so the UI never breaks during a demo.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.agent import cache as agent_cache
from app.agent.tools import TOOL_REGISTRY, call_tool, tool_specs_for_vertex
from app.config import get_settings


# ---------------------------------------------------------------------------
# Vertex bootstrap (service-account only, fail loud if misconfigured)
# ---------------------------------------------------------------------------

_VERTEX_AVAILABLE = False
_VERTEX_ERROR: str | None = None
_GENERATIVE_MODEL = None
_TOOL_OBJECT = None


def _init_vertex_or_record_error() -> None:
    """Initialise Vertex AI with the service-account JSON file.

    Sets `_VERTEX_AVAILABLE`. If the SA file is missing or import fails,
    we record the error and fall back to deterministic stubs at call
    time. We *intentionally* do not raise here so the FastAPI server
    boots even on the dev laptop without GCP credentials - the offline
    path is part of the supported demo flow.
    """
    global _VERTEX_AVAILABLE, _VERTEX_ERROR, _GENERATIVE_MODEL, _TOOL_OBJECT

    s = get_settings()
    if s.llm_offline_mode:
        _VERTEX_ERROR = "LLM_OFFLINE_MODE=true (using cache + stubs only)"
        return

    sa_path = s.resolve(Path(s.google_application_credentials))
    if not sa_path.exists():
        _VERTEX_ERROR = (
            f"service-account file not found at {sa_path}; "
            "running in offline-stub mode"
        )
        return

    try:
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(sa_path)
        import vertexai
        from google.oauth2 import service_account
        from vertexai.generative_models import (
            FunctionDeclaration,
            GenerativeModel,
            Tool,
        )

        creds = service_account.Credentials.from_service_account_file(
            str(sa_path),
            scopes=["https://www.googleapis.com/auth/cloud-platform"],
        )
        vertexai.init(
            project=s.vertex_project or creds.project_id,
            location=s.vertex_location,
            credentials=creds,
        )
        decls = [FunctionDeclaration(**spec) for spec in tool_specs_for_vertex()]
        _TOOL_OBJECT = Tool(function_declarations=decls)
        _GENERATIVE_MODEL = GenerativeModel(s.gemini_model)
        _VERTEX_AVAILABLE = True
    except Exception as e:  # noqa: BLE001
        _VERTEX_ERROR = f"Vertex init failed: {type(e).__name__}: {e}"


_init_vertex_or_record_error()


# ---------------------------------------------------------------------------
# Public dataclasses
# ---------------------------------------------------------------------------


@dataclass
class ToolStep:
    name: str
    args: dict
    result: dict
    ms: float


@dataclass
class AgentResponse:
    recommendation: str
    rationale: str
    tool_trace: list[ToolStep] = field(default_factory=list)
    source: str = "stub"
    model: str = ""

    def to_dict(self) -> dict:
        return {
            "recommendation": self.recommendation,
            "rationale": self.rationale,
            "tool_trace": [
                {"name": s.name, "args": s.args, "result": s.result, "ms": s.ms}
                for s in self.tool_trace
            ],
            "source": self.source,
            "model": self.model,
        }


# ---------------------------------------------------------------------------
# Stub renderer used in offline mode and as a safety fallback
# ---------------------------------------------------------------------------


def _stub_for_decision(decision: dict) -> AgentResponse:
    """Deterministic, engine-grounded fallback when Vertex isn't reachable.

    The whole point of the demo is that the *numbers* are real, so the
    stub still pulls live tool results - it just skips the LLM
    rewriting step and assembles a templated narrative instead.
    """
    sku = decision.get("sku", "")
    from_dc = decision.get("from_dc")
    to_dc = decision.get("to_dc")
    qty = decision.get("qty")
    action = decision.get("action", "DECIDE")

    trace: list[ToolStep] = []

    def step(name: str, args: dict) -> dict:
        t0 = time.time()
        r = call_tool(name, args)
        trace.append(ToolStep(name=name, args=args, result=r, ms=round((time.time() - t0) * 1000, 1)))
        return r

    if sku:
        step("compare_dcs", {"sku": sku})
    if to_dc and sku:
        step("get_demand_rate", {"sku": sku, "dc": to_dc})
    if from_dc and to_dc and qty:
        step("estimate_transfer_cost", {"from_dc": from_dc, "to_dc": to_dc, "units": qty})
    if sku:
        step("get_open_holds", {"sku": sku})
        step("get_open_pos", {"sku": sku})

    one_liner = decision.get("one_liner", "")
    cb = decision.get("cost_breakdown", {})
    save = (cb.get("savings") or 0)
    rec = (
        f"{action} {int(qty or 0)} units of {sku} "
        f"{f'from {from_dc} to {to_dc}' if from_dc and to_dc else f'to {to_dc}' if to_dc else ''}".strip()
    )
    rationale = (
        f"{one_liner}. Expected savings: ${save:,.0f} after freight. "
        "Inventory available at the source DC, demand projected at "
        f"{decision.get('daily_demand', 0):.1f} units/day at the destination. "
        "Reasoning grounded in DuckDB tool calls (see trace)."
    )
    return AgentResponse(
        recommendation=rec,
        rationale=rationale,
        tool_trace=trace,
        source="stub",
        model="offline-stub",
    )


def _stub_for_question(question: str, answer: dict) -> AgentResponse:
    """Stub for /ask when Vertex is offline. Wrap a tool-or-SQL result
    in a templated answer."""
    summary = answer.get("summary") or answer.get("_method") or ""
    rec = f"Answer to: {question.strip()}"
    rationale = f"{summary}. Result attached."
    return AgentResponse(
        recommendation=rec,
        rationale=rationale,
        tool_trace=[ToolStep(name="raw_result", args={"question": question}, result=answer, ms=0)],
        source="stub",
        model="offline-stub",
    )


# ---------------------------------------------------------------------------
# Vertex call loop
# ---------------------------------------------------------------------------


SYSTEM_PROMPT_DECISION = (
    "You are the PoP Fulfillment Copilot. You support inventory ops at "
    "Prince of Peace, a 350-SKU food/wellness brand with three US DCs "
    "(SF, NJ, LA). Your job is to take a single inventory imbalance or "
    "PO reroute and explain the recommended action in 2-3 plain-English "
    "sentences, grounded in tool call results. \n\n"
    "Operating rules:\n"
    "- ALWAYS call tools to verify numbers before stating them. Never "
    "invent a number.\n"
    "- Use `available` (not `on_hand`) - holds are not bookable.\n"
    "- Filter chargebacks to operational only (TPRs excluded).\n"
    "- Cite the cost-vs-wait math and the OTIF impact.\n"
    "- Keep the final answer short. Detail goes in the tool_trace, not "
    "the prose.\n"
    "- If a tool returns an error, retry once with adjusted args, then "
    "explain the limitation honestly."
)

SYSTEM_PROMPT_ASK = (
    "You are the PoP Fulfillment Copilot's Q&A surface. Answer the "
    "user's question using the curated tool functions. Prefer tools "
    "over speculation. When a tool returns numbers, quote them "
    "verbatim. End with one sentence that names the source table or "
    "method (e.g. 'sourced from `chargebacks` filtered to operational "
    "only')."
)


def _vertex_loop(system: str, user: str, max_steps: int = 6) -> AgentResponse:
    from vertexai.generative_models import (
        Content,
        GenerationConfig,
        Part,
    )

    chat = _GENERATIVE_MODEL.start_chat(  # type: ignore[union-attr]
        history=[Content(role="user", parts=[Part.from_text(system)])]
    )
    trace: list[ToolStep] = []
    user_msg: Any = user
    last_text = ""

    for _ in range(max_steps):
        resp = chat.send_message(
            user_msg,
            tools=[_TOOL_OBJECT],
            generation_config=GenerationConfig(temperature=0.1, max_output_tokens=2048),
        )
        cand = resp.candidates[0]
        fn_calls: list[Any] = []
        text_parts: list[str] = []
        for part in cand.content.parts:
            if getattr(part, "function_call", None) and part.function_call.name:
                fn_calls.append(part.function_call)
            elif getattr(part, "text", None):
                text_parts.append(part.text)

        if fn_calls:
            # Gemini requires a function_response part for EVERY function_call
            # part emitted in the same turn, in the same order.
            response_parts: list[Any] = []
            for fc in fn_calls:
                args = dict(fc.args or {})
                t0 = time.time()
                result = call_tool(fc.name, args)
                trace.append(
                    ToolStep(
                        name=fc.name,
                        args=args,
                        result=result,
                        ms=round((time.time() - t0) * 1000, 1),
                    )
                )
                response_parts.append(
                    Part.from_function_response(
                        name=fc.name, response={"content": result}
                    )
                )
            user_msg = response_parts
            continue

        last_text = "\n".join(text_parts).strip() or last_text
        break

    rec, rationale = _split_two_sentences(last_text)
    return AgentResponse(
        recommendation=rec,
        rationale=rationale,
        tool_trace=trace,
        source="live",
        model=get_settings().gemini_model,
    )


def _split_two_sentences(text: str) -> tuple[str, str]:
    if not text:
        return ("", "")
    parts = text.split(".", 1)
    if len(parts) == 1:
        return (parts[0].strip(), "")
    return (parts[0].strip() + ".", parts[1].strip())


# ---------------------------------------------------------------------------
# Public entry points (cached)
# ---------------------------------------------------------------------------


def status() -> dict:
    return {
        "vertex_available": _VERTEX_AVAILABLE,
        "vertex_error": _VERTEX_ERROR,
        "model": get_settings().gemini_model,
        "offline_mode": get_settings().llm_offline_mode,
    }


def explain_decision(decision: dict, force_refresh: bool = False) -> AgentResponse:
    key = agent_cache.make_key(
        {
            "kind": "decision",
            "id": decision.get("decision_id") or decision.get("id"),
            "action": decision.get("action"),
            "sku": decision.get("sku"),
            "from_dc": decision.get("from_dc"),
            "to_dc": decision.get("to_dc"),
            "qty": decision.get("qty"),
            "model": get_settings().gemini_model,
        }
    )

    def _go() -> dict:
        if not _VERTEX_AVAILABLE:
            return _stub_for_decision(decision).to_dict()
        try:
            user = (
                f"Recommend an action for this decision card.\n\n"
                f"Engine output (verify with tools):\n"
                f"{json.dumps(decision, indent=2, default=str)[:6000]}"
            )
            return _vertex_loop(SYSTEM_PROMPT_DECISION, user).to_dict()
        except Exception as e:  # noqa: BLE001
            stub = _stub_for_decision(decision)
            stub.rationale = f"[Vertex error: {e}] " + stub.rationale
            return stub.to_dict()

    if force_refresh:
        agent_cache.cache_put(key, _go())
        return AgentResponse(**_filter_response_fields(agent_cache.cache_get(key) or {}))
    payload = agent_cache.cached_call(key, _go)
    return AgentResponse(**_filter_response_fields(payload))


def answer_question(question: str, mode: str = "auto") -> AgentResponse:
    """Answer a free-text question, with mode = auto | tools | sql."""
    key = agent_cache.make_key(
        {"kind": "ask", "q": question.strip(), "mode": mode, "model": get_settings().gemini_model}
    )

    def _go() -> dict:
        if mode == "sql":
            from app.agent.nl_sql import execute_nl_sql, schema_brief
            if not _VERTEX_AVAILABLE:
                return _stub_for_question(question, {"summary": "SQL mode requires Vertex; offline stub returned."}).to_dict()
            try:
                from vertexai.generative_models import GenerationConfig
                resp = _GENERATIVE_MODEL.generate_content(  # type: ignore[union-attr]
                    [
                        schema_brief(),
                        f"User question: {question}\n\nReturn ONE SELECT.",
                    ],
                    generation_config=GenerationConfig(temperature=0.0, max_output_tokens=512),
                )
                sql = resp.text.strip() if hasattr(resp, "text") else ""
                r = execute_nl_sql(sql)
                return AgentResponse(
                    recommendation=r.summary or "SQL ran",
                    rationale=f"SQL: {r.sql}; rows={r.row_count}; ms={r.elapsed_ms}.",
                    tool_trace=[
                        ToolStep(
                            name="nl_sql.execute",
                            args={"sql": r.sql},
                            result={
                                "rows": r.rows[:50],
                                "columns": r.columns,
                                "truncated": r.truncated,
                                "error": r.error,
                            },
                            ms=r.elapsed_ms,
                        )
                    ],
                    source="live",
                    model=get_settings().gemini_model,
                ).to_dict()
            except Exception as e:  # noqa: BLE001
                return _stub_for_question(question, {"summary": f"SQL failed: {e}"}).to_dict()

        if not _VERTEX_AVAILABLE:
            return _stub_for_question(question, {"summary": "Offline stub - tools were not invoked."}).to_dict()
        try:
            return _vertex_loop(SYSTEM_PROMPT_ASK, question).to_dict()
        except Exception as e:  # noqa: BLE001
            stub = _stub_for_question(question, {"summary": f"Vertex error: {e}"})
            return stub.to_dict()

    payload = agent_cache.cached_call(key, _go)
    return AgentResponse(**_filter_response_fields(payload))


def _filter_response_fields(payload: dict) -> dict:
    """Restore dataclass shape from cached JSON dict."""
    trace_in = payload.get("tool_trace", []) or []
    trace = [
        ToolStep(
            name=t.get("name", ""),
            args=t.get("args", {}) or {},
            result=t.get("result", {}) or {},
            ms=float(t.get("ms", 0) or 0),
        )
        for t in trace_in
    ]
    return {
        "recommendation": payload.get("recommendation", ""),
        "rationale": payload.get("rationale", ""),
        "tool_trace": trace,
        "source": payload.get("source", "cache"),
        "model": payload.get("model", get_settings().gemini_model),
    }
