.PHONY: help install ingest calibrate backend web demo clean smoke

help:
	@echo "Targets:"
	@echo "  install   - install backend + frontend deps"
	@echo "  ingest    - run loader.py (Inbox -> DuckDB)"
	@echo "  calibrate - derive penalty averages + customer profiles from DuckDB"
	@echo "  backend   - boot FastAPI on :8001"
	@echo "  web       - boot Next.js on :3001"
	@echo "  demo      - boot both (backend + frontend) via start_all.sh"
	@echo "  smoke     - hit /api/health"
	@echo "  clean     - remove state/ artefacts"

install:
	cd backend && python3 -m venv .venv && . .venv/bin/activate && pip install --upgrade pip && pip install -r requirements.txt
	cd frontend && npm install

ingest:
	cd backend && . .venv/bin/activate && python -m app.ingest.loader

calibrate:
	cd backend && . .venv/bin/activate && python -m scripts.calibrate

backend:
	cd backend && ./start.sh

web:
	cd frontend && ./start.sh

demo:
	./start_all.sh

smoke:
	curl -s http://127.0.0.1:8001/api/health | python3 -m json.tool

clean:
	rm -rf state/copilot.duckdb state/copilot.sqlite state/decisions.jsonl state/llm_cache/*
