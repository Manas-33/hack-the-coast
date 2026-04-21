"""FastAPI application entrypoint.

Mounts CORS for the local Next.js frontend and registers all routers.
Phase 0 ships stub responses so the frontend can boot end-to-end before
the engine + agent layers are wired up.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    ask,
    calibration,
    decision,
    export,
    health,
    holds,
    inbound,
    inbox,
    otif,
    patterns,
    rewind,
)
from app.config import get_settings

settings = get_settings()

app = FastAPI(
    title="PoP Fulfillment Copilot",
    version="0.1.0",
    description=(
        "Single-laptop fulfillment copilot for Prince of Peace. Reads the same "
        "Excel exports PoP produces today, surfaces a queue of pre-drafted "
        "decisions, and writes approved actions back to /outbox as XLSX."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:3001",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:3001",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(inbox.router, prefix="/api", tags=["inbox"])
app.include_router(decision.router, prefix="/api", tags=["decision"])
app.include_router(rewind.router, prefix="/api", tags=["rewind"])
app.include_router(patterns.router, prefix="/api", tags=["patterns"])
app.include_router(inbound.router, prefix="/api", tags=["inbound"])
app.include_router(otif.router, prefix="/api", tags=["otif"])
app.include_router(holds.router, prefix="/api", tags=["holds"])
app.include_router(ask.router, prefix="/api", tags=["ask"])
app.include_router(export.router, prefix="/api", tags=["export"])
app.include_router(calibration.router, prefix="/api", tags=["calibration"])


@app.get("/")
def root() -> dict[str, str]:
    return {"service": "pop-fulfillment-copilot", "status": "ok"}
