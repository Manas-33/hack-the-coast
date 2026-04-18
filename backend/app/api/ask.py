"""Natural-language analytics surface (tier 1 tools + tier 2 NL->SQL)."""
from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.agent.nl_sql import execute_nl_sql, schema_brief
from app.agent.runner import answer_question


router = APIRouter()


class AskRequest(BaseModel):
    question: str
    mode: str = "auto"  # "auto" | "tools" | "sql"


@router.post("/ask")
def ask(payload: AskRequest) -> dict:
    resp = answer_question(payload.question, mode=payload.mode)
    return {
        "question": payload.question,
        "mode": payload.mode,
        **resp.to_dict(),
    }


class SqlRequest(BaseModel):
    sql: str


@router.post("/ask/sql")
def run_sql(payload: SqlRequest) -> dict:
    """Direct read-only SQL escape hatch (Tier 2). Used by the demo to
    show that the model emits real SQL the user can audit."""
    r = execute_nl_sql(payload.sql)
    return {
        "sql": r.sql,
        "rows": r.rows[:200],
        "columns": r.columns,
        "row_count": r.row_count,
        "truncated": r.truncated,
        "elapsed_ms": r.elapsed_ms,
        "error": r.error,
        "summary": r.summary,
    }


@router.get("/ask/schema")
def get_schema_brief() -> dict:
    return {"schema_brief": schema_brief()}


@router.get("/ask/suggestions")
def get_suggestions() -> dict:
    """Pre-warmed canned questions used in the demo. Each one has a
    pre-cached response in state/llm_cache when Phase 5 is complete."""
    return {
        "questions": [
            "Which 5 customers cost us the most in operational chargebacks last 12 months?",
            "Top 10 SKUs by chargeback dollars last quarter (operational only)",
            "Where did POP Ginger Chews have the most stockout-style chargebacks?",
            "Show me vendor reliability for our top 10 suppliers (mean and p95 lead time)",
            "How does DC inventory health compare across SF, NJ, and LA today?",
        ],
    }
