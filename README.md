# PoP Fulfillment Copilot

Single-laptop fulfillment copilot for Prince of Peace, built for Hack the Coast 2026, Prompt 3 (Inventory Imbalance & Fulfillment).

## Quick start

```bash
# 1. Install backend deps
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Place your GCP service-account JSON at backend/secrets/vertex-sa.json
cd ..

# 2. Install frontend deps (already done if you ran create-next-app)
cd frontend && npm install && cd ..

# 3. Boot both
./start_all.sh   # backend :8001, frontend :3001
# open http://127.0.0.1:3001
```

## Layout

- `backend/` - FastAPI + DuckDB ingest + decision engine + Vertex AI agent
- `frontend/` - Next.js 16 + Tailwind 4 + shadcn/ui + Recharts + Framer Motion
- `inbox/` - symlinks to PoP source files (file-in pattern, no DB connector)
- `outbox/` - written XLSX (transfers, draft POs, reroutes, daily brief)
- `state/` - DuckDB analytical store, SQLite mutable state, JSONL audit log
- `POP - Hack The Coast 2026 - FILE REPOSITORY/` - source files, never modified

## Vertex AI auth

Service-account JSON only. Drop it at `backend/secrets/vertex-sa.json`. The path is read from `GOOGLE_APPLICATION_CREDENTIALS` in `backend/.env`. We never call `genai.configure(api_key=...)`.

## Demo flow

See `cursor_hackathon_project_ideas_and_prom.md` and the build plan in `~/.cursor/plans/`.
