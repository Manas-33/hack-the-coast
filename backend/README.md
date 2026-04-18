# PoP Fulfillment Copilot - Backend

FastAPI + DuckDB + Vertex AI service.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Drop GCP service-account JSON at secrets/vertex-sa.json
./start.sh   # uvicorn on :8001
```

## Layout

```
app/
  main.py            FastAPI entrypoint, registers all routers
  config.py          Settings (env) + CostModelConfig (yaml)
  ingest/            Inbox -> DuckDB loader, schema_resolver, reconstruct, hygiene
  engine/            demand, imbalance, cost_model, otif, backtest
  agent/             Vertex AI runner, curated tools, NL->SQL, extract
  api/               FastAPI routers (one file per surface)
  export/            XLSX writers for /outbox
schema.yaml          canonical-name <-> source-column aliases
config.yaml          tunable engine parameters
secrets/             gitignored; holds vertex-sa.json
```
