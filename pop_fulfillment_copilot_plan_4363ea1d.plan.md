---
name: PoP Fulfillment Copilot Plan
overview: Build "Rewind" — a single-laptop fulfillment copilot for Hack the Coast 2026 Prompt 3, organized as two top-level folders (backend + frontend) with a live-computed backtest whose model parameters live in a tunable config file. One day, four engineers, every Prompt 3 deliverable visibly checked.
todos:
  - id: phase0-scaffold
    content: "Phase 0: Scaffold /backend (FastAPI skeleton + deps), /frontend (Next.js + Tailwind + shadcn), symlink data files into /inbox, smoke-test backend at :8001 and frontend at :3001 with CORS + rewrites working."
    status: completed
  - id: phase1-data-spine
    content: "Phase 1 (Eng 1): Build schema.yaml from POP_DataDictionary.xlsx, ingest all 11 source files into DuckDB, implement backward inventory reconstruction with confidence decay, hygiene rules (available vs on_hand, TPR filter, MOQ, pallet rounding), channel-aware demand rate, master_frame view."
    status: completed
  - id: phase2-decision-engine
    content: "Phase 2 (Eng 2): Build config.py + config.yaml tunable model, imbalance detector + risk-rank score, transfer-vs-wait cost model with OTIF + delivery window terms, OTIF estimator, Manual Baseline simulator, 2024 backtest harness with cached aggregate result."
    status: completed
  - id: phase3-ai-layer
    content: "Phase 3 (Eng 3): Wire Vertex AI gemini-3.1-pro-preview function-calling runner, implement curated tool functions (Tier 1), NL->SQL escape hatch on read-only DuckDB (Tier 2), LLM extraction over Remarks + transfer-request notes, LLM cache for offline-safe demo."
    status: completed
  - id: phase4-frontend
    content: "Phase 4 (Eng 4): Build Inbox + Decision Drawer (Framer Motion) + Rewind + Patterns + Inbound + OTIF + Holds + Ask + Limitations screens with shadcn/ui + Recharts; keyboard shortcuts; Excel export buttons; replay-historical-date flow."
    status: completed
  - id: phase5-demo-polish
    content: "Phase 5: Pre-cache LLM responses for 5 canned /ask questions + 3 hero Decision Drawer traces, lock backtest config, build two closing slides (rubric checklist + Path to Monday), rehearse 9-beat demo to <=7 minutes, verify start_all.sh from cold boot."
    status: completed
isProject: false
---

# PoP Fulfillment Copilot — Build Plan

## 1. Repository layout

Two top-level folders at workspace root, plus shared data/state directories. One `make` target to start each side.

```
/Users/dalvi/Downloads/Projects/quadcode/
  POP - Hack The Coast 2026 - FILE REPOSITORY/   (DO NOT MODIFY — source data)
  Prince of Peace Supply Chain Project HTC1016.pdf
  cursor_hackathon_project_ideas_and_prom.md
  /backend/                     <-- FastAPI + DuckDB + ingestion + agent
    /app/
      main.py                   FastAPI entrypoint
      config.py                 model parameter tuning (see section 5)
      /ingest/
        loader.py               /inbox -> DuckDB
        schema_resolver.py      schema.yaml aliasing
        reconstruct.py          backward inventory
        hygiene.py              available vs on_hand, TPR filter, MOQ, pallet rounding
      /engine/
        demand.py               channel-aware demand rate
        imbalance.py            detector + risk score
        cost_model.py           transfer-vs-wait incl. OTIF + window
        backtest.py             2024 replay; manual baseline simulator
        otif.py                 per-customer OTIF estimator
      /agent/
        tools.py                curated tool functions (Tier 1)
        nl_sql.py               NL->SQL escape hatch (Tier 2, read-only DuckDB)
        runner.py               Vertex AI gemini-3.1-pro-preview function-calling loop
        extract.py              LLM extraction over Remarks + transfer requests
      /api/
        inbox.py                GET /api/inbox
        decision.py             GET /api/decision/{id}, POST /api/decision/{id}/approve
        rewind.py               GET /api/rewind, POST /api/rewind/replay
        patterns.py             GET /api/patterns
        inbound.py              GET /api/inbound, POST /api/inbound/{po}/reroute
        otif.py                 GET /api/otif
        holds.py                GET /api/holds
        ask.py                  POST /api/ask  (tier 1 + tier 2)
        export.py               POST /api/export/{kind}
        health.py               GET /api/health (data-freshness)
      /export/
        salespad_writer.py      writes /outbox/*.xlsx
        dispute_pkg.py          per-CB dispute packages
    /tests/
    schema.yaml                 column aliasing (built by Eng 1 from POP_DataDictionary.xlsx)
    pyproject.toml              uv/pip
    requirements.txt            (or uv.lock)
    start.sh                    `uvicorn app.main:app --reload --port 8001`
    .env.example                VERTEX_PROJECT, VERTEX_LOCATION, GEMINI_MODEL=gemini-3.1-pro-preview, GOOGLE_APPLICATION_CREDENTIALS=./secrets/vertex-sa.json
    /secrets/                   gitignored; holds vertex-sa.json (service-account key)
    .gitignore                  ignores /secrets, /state, /outbox, /inbox/archive, .venv, __pycache__
    README.md
  /frontend/                    <-- Next.js + Tailwind + shadcn/ui
    /app/
      layout.tsx                global shell, header, data-freshness badge
      page.tsx                  / -> Inbox
      /rewind/page.tsx
      /patterns/page.tsx
      /inbound/page.tsx
      /otif/page.tsx
      /holds/page.tsx
      /ask/page.tsx
      /limitations/page.tsx
    /components/
      InboxRow.tsx
      DecisionDrawer.tsx        Framer Motion slide-in
      AgentTrace.tsx            collapsible tool-call trace
      KpiBadge.tsx              header KPIs
      ConfidenceTag.tsx
      RiskScoreBadge.tsx        hover -> formula
      CostCards.tsx             Wait vs Transfer
      OtifLine.tsx, WindowLine.tsx, AvailableLine.tsx
      ChargebackBars.tsx        Recharts
      DcCauseHeatmap.tsx
      MonthlyTrend.tsx
      RewindCard.tsx
      ReplayButton.tsx
      ExportButton.tsx
    /lib/
      api.ts                    fetch helpers -> backend
      types.ts                  shared types (mirror backend pydantic models)
    tailwind.config.ts
    package.json
    start.sh                    `pnpm dev --port 3001`
    README.md
  /inbox/                       <-- symlinks to actual data files (created in Phase 0)
  /outbox/                      <-- written by backend
    transfers_pending.xlsx
    draft_pos.xlsx
    reroute_recommendations.xlsx
    daily_brief.xlsx
    /dispute_packages/
  /state/
    copilot.duckdb
    copilot.sqlite
    decisions.jsonl
    /llm_cache/
  start_all.sh                  starts backend + frontend (background) for the demo
  Makefile                      `make ingest`, `make backend`, `make web`, `make demo`
```

Both apps run on the same laptop: backend on `:8001`, frontend on `:3001`. Frontend `next.config.js` rewrites `/api/*` to `http://localhost:8001/api/*`.

## 2. Architecture (one-page view)

```mermaid
flowchart LR
    subgraph PoPExports[Source Excel files]
        Sales[POP_SalesTransactionHistory.csv]
        Inv[POP_InventorySnapshot.xlsx]
        CB[POP_ChargeBack_Deductions_Penalties_Freight.xlsx]
        PO[POP_PurchaseOrderHistory.XLSX]
        Imp[POP_ImportShipmentStatus.xlsx]
        Tx[POP_InternalTransferHistory.XLSX]
        TxR[POP_InternalTransferRequests.xlsx]
        Vendor[POP_VendorMaster.xlsx]
        Item[POP_ItemSpecMaster.xlsx]
        Channel[SLPRSNID_SALESCHANNEL_KEY.xlsx]
    end

    PoPExports -->|symlink| Inbox[/inbox folder/]
    Inbox --> Loader[loader.py + schema_resolver]
    Loader --> Duck[(DuckDB copilot.duckdb)]
    Loader --> Reconstruct[reconstruct.py backward inventory]
    Reconstruct --> Duck

    Duck --> Engine[Decision engine demand + imbalance + cost_model]
    Duck --> Backtest[backtest.py 2024 replay]
    Engine --> SQLite[(SQLite copilot.sqlite + decisions.jsonl)]

    Engine --> Agent[Tool-calling agent Vertex AI gemini-3.1-pro-preview]
    Duck --> NLSQL[NL to SQL read-only sandbox]
    Agent --> API[FastAPI :8001]
    NLSQL --> API
    Backtest --> API
    SQLite --> API

    API --> Web[Next.js :3001]
    Web --> Outbox[/outbox XLSX writer/]
    Web --> Dispute[Dispute packages]
```

## 3. Phase 0 — Scaffold (60 min, all four engineers)

Critical because nothing else compiles without it.

1. Create `/backend` skeleton:
   - `python -m venv .venv` (or `uv init`), pin Python 3.11+
   - `requirements.txt`: `fastapi uvicorn[standard] duckdb pandas openpyxl pyyaml pydantic python-dotenv google-cloud-aiplatform google-auth sqlite-utils orjson rich`
   - `app/main.py` mounts CORS for `http://localhost:3001`, registers all routers as stubs returning fake JSON.
   - `start.sh` boots uvicorn on `:8001`.
   - **Vertex AI auth — service account only, no API keys:**
     - Create a GCP service account with role `roles/aiplatform.user` on the target project.
     - Generate a JSON key, save it as `backend/secrets/vertex-sa.json`. Add `secrets/` to `.gitignore` immediately.
     - Add to `backend/.env`: `GOOGLE_APPLICATION_CREDENTIALS=./secrets/vertex-sa.json`, `VERTEX_PROJECT=<gcp-project>`, `VERTEX_LOCATION=us-central1`, `GEMINI_MODEL=gemini-3.1-pro-preview`.
     - `start.sh` `export $(grep -v '^#' .env | xargs)` before launching uvicorn so the SDK picks up `GOOGLE_APPLICATION_CREDENTIALS` via Application Default Credentials.
     - **Never** call `genai.configure(api_key=...)` anywhere in the codebase. Only `vertexai.init(project=..., location=...)` which uses ADC under the hood.
2. Create `/frontend` skeleton:
   - `pnpm dlx create-next-app@latest frontend --ts --tailwind --app --src-dir false --eslint`
   - `pnpm dlx shadcn@latest init`; add components: `button card sheet badge tooltip toast tabs separator skeleton scroll-area dialog dropdown-menu`
   - `pnpm add framer-motion recharts lucide-react`
   - `next.config.js` rewrite: `/api/:path*` -> `http://localhost:8001/api/:path*`
3. Create `/inbox` with symlinks to actual data so the source files stay untouched:
   ```bash
   ln -s "$(pwd)/POP - Hack The Coast 2026 - FILE REPOSITORY/POP_SalesTransactionHistory.csv" inbox/sales_history.csv
   ln -s ".../POP_InventorySnapshot.xlsx" inbox/inventory_snapshot.xlsx
   ln -s ".../POP_ChargeBack_Deductions_Penalties_Freight.xlsx" inbox/chargebacks.xlsx
   ln -s ".../POP_PurchaseOrderHistory.XLSX" inbox/po_history.xlsx
   ln -s ".../POP_ImportShipmentStatus.xlsx" inbox/import_shipment_status.xlsx
   ln -s ".../POP_InternalTransferHistory.XLSX" inbox/transfer_history.xlsx
   ln -s ".../POP_InternalTransferRequests.xlsx" inbox/transfer_requests.xlsx
   ln -s ".../POP_VendorMaster.xlsx" inbox/vendor_master.xlsx
   ln -s ".../POP_ItemSpecMaster.xlsx" inbox/sku_master.xlsx
   ln -s ".../SLPRSNID_SALESCHANNEL_KEY.xlsx" inbox/sales_channel_key.xlsx
   ```
4. Create `/outbox`, `/state`, `/state/llm_cache` (empty).
5. Eng 1 reads `POP_DataDictionary.xlsx` and authors first-pass `backend/schema.yaml` (canonical -> source column aliases). This unblocks everyone.
6. Verify smoke test: `curl http://localhost:8001/api/health` returns `{"status":"ok","data_freshness":null}` and the frontend boots at `http://localhost:3001` rendering an empty Inbox shell.

Gate: nobody starts Phase 1+ until smoke test passes.

## 4. Phase 1 — Data spine (Eng 1, by lunch)

Goal: a queryable DuckDB store and a stable `master_frame` view.

- `backend/app/ingest/loader.py`:
  - For every file in `/inbox`, read with pandas (CSV) or openpyxl (XLSX, multi-sheet), apply `schema_resolver` to rename to canonical, write into DuckDB tables: `sales`, `inventory_snapshot`, `chargebacks`, `po_history`, `open_pos`, `import_shipments`, `transfer_history`, `transfer_requests`, `vendor_master`, `sku_master`, `sales_channel_key`, `freight_rates`.
  - Idempotent: drop-and-replace tables; archive prior versions to `/inbox/archive/` with SHA-256 stamp.
  - Soft-fail validation: missing optional columns produce warnings table `ingest_warnings`.
- `backend/app/ingest/schema_resolver.py`:
  - Loads `schema.yaml`, returns column-rename map per file.
- `backend/app/ingest/reconstruct.py`:
  - Function `reconstruct_inventory(sku, dc, target_date)` walks back day-by-day from current snapshot using sales + PO receipts + transfers, returns `(estimated_on_hand, confidence)` where confidence decays per day.
  - Materialize `inventory_history` view in DuckDB for last 18 months at weekly granularity (good enough for backtest).
- `backend/app/ingest/hygiene.py`:
  - Always derive `available = on_hand - allocated_holds` (per PDF p.4).
  - TPR cause-code list lives here as constant; functions `is_tpr(cause_code)` and `chargebacks_operational_only()`.
  - `ceil_pallets(units, units_per_pallet)`; `enforce_moq(qty, moq)`; `lead_time_z(po_history, z=1.65)`.
- `backend/app/engine/demand.py`:
  - `demand_rate(sku, dc, window=28, channel_aware=True)` — joins sales to `sales_channel_key` (via SLPRSNID), applies channel-specific policy:
    - Mainstream/HealthFood: rolling mean
    - Asian Ethnic: mean \* spike_multiplier where spike_multiplier = max(7d) / mean(28d)
    - eCom: Croston-style for long-tail
- Build a SQL view `master_frame` joining everything keyed on `(sku, dc, as_of_date)` with the columns listed in section 7.1 of the project description.
- `backend/app/api/health.py`: returns DuckDB row counts per table, latest ingest timestamp, warnings count.

Deliverable check: `python -m app.ingest.loader` populates `state/copilot.duckdb`; `SELECT count(*) FROM sales` returns ~237K; `master_frame` returns rows for arbitrary (sku, dc) lookups.

## 5. Phase 2 — Decision engine + backtest (Eng 2, by 4pm)

Goal: a real `$X preventable in 2024` number.

- `backend/app/config.py` — single source of truth for tunable parameters (per the user's "live with guards" choice):
  ```python
  class CostModelConfig(BaseModel):
      penalty_avg_by_cause: dict[str, float] = {"CRED02": 1400, "CRED15": 1900, ...}
      penalty_overrides_by_customer: dict[str, dict[str, float]] = {}
      transfer_cost_multiplier: float = 1.0
      otif_weight: float = 1.0
      otif_drop_per_miss: float = 0.4
      otif_revenue_at_risk_pct: float = 0.03
      window_miss_default_prob: float = 0.35
      backtest_lookback_days: int = 14
      confidence_decay_per_day: float = 0.995
      risk_score_weights: dict[str, float] = {"dos": 0.35, "demand": 0.20, "orders_in_window": 0.15, "history": 0.20, "otif": 0.10}
  ```
  Loaded from `backend/config.yaml` so we can tune live without code edits. Surface every value used in the response payload so the UI can show it on hover.
- `backend/app/engine/imbalance.py`:
  - `detect_imbalances(as_of_date)` returns rows where `company_dos >= 60 and any_dc_dos < 10`.
  - `risk_score(sku, dc, day)` per the formula in section 7.4 of the project description, using config weights.
- `backend/app/engine/cost_model.py`:
  - `wait_cost(...)` = E[short-ship penalty] + E[late-delivery penalty] + OTIF term + window-miss term.
  - `transfer_cost(...)` = `ceil(units/units_per_pallet) * $/pallet[from->to] + handling`.
  - Returns `Decision { action, savings, confidence, components, tool_inputs }`.
- `backend/app/engine/otif.py`:
  - Estimate per-customer OTIF from line-level fill-rate \* on-time-rate from sales joined to PO promised dates. External thresholds (Walmart 95%, Costco 98%, Sprouts 96%, etc.) hardcoded in `config.yaml`.
- `backend/app/engine/backtest.py`:
  - For each operational chargeback in 2024 (TPRs filtered):
    1. Reconstruct inventory state at T-14 using `reconstruct_inventory`.
    2. Run Copilot engine -> would it have triggered a transfer? estimated savings.
    3. Run Manual Baseline (reactive only, on_hand-based, no FDA awareness) -> what would it have done? typically nothing.
    4. Record real outcome, manual outcome, copilot outcome, deltas, confidence band.
  - Aggregate: `preventable_$_copilot`, `preventable_$_manual`, `events_replayed`, `additional_freight_spent`, `net_pnl_lift`.
  - Cache result in `state/copilot.sqlite` keyed on config hash so demo doesn't re-run unless config changes.
- `backend/app/api/rewind.py`: serves aggregate stats + 3 hand-picked cards (top by `net_pnl_lift`) + endpoint `POST /api/rewind/replay` that returns the Inbox-as-of-historical-date for the "Replay this decision" button.
- `backend/app/api/inbox.py`, `decision.py`, `patterns.py`, `inbound.py`, `otif.py`, `holds.py`: thin wrappers over engine + DuckDB queries.

Deliverable check: `curl http://localhost:8001/api/rewind` returns aggregate JSON with a real dollar number; `/api/inbox` returns >= 5 ranked decisions for today's snapshot.

## 6. Phase 3 — AI layer (Eng 3, by 4pm)

Goal: visible, dependable agent reasoning in the Decision Drawer + a working `/ask`.

- `backend/app/agent/runner.py`:
  - Vertex AI client via `google-cloud-aiplatform` (`vertexai.generative_models`), model `gemini-3.1-pro-preview`.
  - **Auth via service account only.** At module import time:
    ```python
    import os, vertexai
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_file(
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"],
        scopes=["https://www.googleapis.com/auth/cloud-platform"],
    )
    vertexai.init(
        project=os.environ["VERTEX_PROJECT"],
        location=os.environ["VERTEX_LOCATION"],
        credentials=creds,
    )
    ```
    No `api_key` parameter anywhere. No fallback to `genai.configure(api_key=...)`. If the SA file is missing, the module raises a clear `RuntimeError` at import — fail loud, not silently with a different auth path.
  - Function-calling loop: receive context pack -> model emits tool calls -> we execute -> feed back -> model emits final recommendation + plain-English justification.
  - Returns `{ recommendation, rationale, tool_trace: [{name, args, result, ms}] }`.
  - All responses cached to `state/llm_cache/<context_hash>.json` for offline demo safety.
- `backend/app/agent/tools.py` (Tier 1, curated):
  ```python
  get_available_inventory(sku, dc)
  get_open_holds(sku)
  get_demand_rate(sku, dc, window=28, channel_aware=True)
  get_open_pos(sku)
  check_inbound_fda_holds(po_number)
  check_reroute_feasibility(po_number, target_dc)
  get_customer_delivery_window(customer)
  get_customer_otif_score(customer)
  get_customer_chargeback_history(customer, cause_code)
  estimate_transfer_cost(from_dc, to_dc, pallets)
  top_chargebacks_by(dimension, n, since_date, exclude_tprs=True)
  sku_history(sku, dc, window_days)
  imbalances_today(severity_threshold)
  compare_dcs(sku, date)
  draft_transfer(...)
  draft_po(...)
  draft_reroute(...)
  ```
  Each is a thin function over DuckDB or the engine. Return JSON-serializable dicts.
- `backend/app/agent/nl_sql.py` (Tier 2, escape hatch):
  - Open DuckDB in `read_only=True` mode in a separate connection.
  - Build a schema brief (table names, columns, types) and inject as system prompt.
  - LLM emits SQL; we run it; return `{sql, rows, rendered_summary}`.
  - Hard timeout 5s; row limit 1000.
- `backend/app/agent/extract.py`:
  - Run gemini-3.1-pro-preview over `import_shipments.Remarks` and `transfer_requests` weekly notes once at ingest.
  - Output: structured columns `fda_hold:bool`, `oos_flag:bool`, `shelf_life_urgency:enum`, `urgency_text:str`. Persisted to DuckDB tables `import_shipments_extracted`, `transfer_requests_extracted`.
  - Used as ground-truth labels in the backtest evaluation slide ("our system flagged 47 of the 52 SKUs your staff manually flagged as URGENT").
- `backend/app/api/ask.py`:
  - POST `{question, mode: "auto"|"tools"|"sql"}` -> response.
  - Pre-cache 5 canned demo questions to `state/llm_cache/` with manual JSON edits if needed for demo guarantee.

Deliverable check: `curl -X POST /api/decision/T-31541-LA` returns full agent trace; `/api/ask` answers the 5 canned questions in under 3s each.

## 7. Phase 4 — Frontend (Eng 4, by 5pm)

Goal: every screen rendered, click-through demo flows.

Build order, hardest-first to fail fast:

1. **`/` Inbox** — `app/page.tsx`
   - Header: greeting, KPIs (`KpiBadge`), data-freshness, filter chips.
   - Rows via `InboxRow` component (severity dot, action verb, SKU, one-liner, `RiskScoreBadge`, `ConfidenceTag`).
   - Click row -> `DecisionDrawer` (shadcn Sheet + Framer Motion).
   - Keyboard: `J/K/A/R/E` via global handler.
2. **Decision Drawer** — `components/DecisionDrawer.tsx`
   - Three panels (Recommendation / Numbers / Trace).
   - `CostCards`, `OtifLine`, `WindowLine`, `AvailableLine`.
   - `AgentTrace` collapsible, monospace, indent guides.
   - `[Approve]` posts to `/api/decision/{id}/approve` -> toast with outbox row number.
3. **`/rewind`** — narrative page
   - Hero numbers from `/api/rewind`.
   - Cause-code stacked bar (`ChargebackBars`).
   - 3 `RewindCard`s with `[Replay this decision -> ]` button that navigates to `/?as_of=2024-05-31&highlight=...`.
   - Aggregate footer.
4. **`/patterns`** — 5 panels (`ChargebackBars`, `DcCauseHeatmap`, `MonthlyTrend`, customer/SKU bar grids).
   - Two toggles (`Operational only / All`, `Preventable / All`).
5. **`/inbound`** — table + per-row `[Approve reroute]` button -> `salespad_writer`.
6. **`/otif`** — per-customer cards with score + threshold + trend line.
7. **`/holds`** — Hidden Inventory widget on Inbox header + `/holds` page with table.
8. **`/ask`** — single chat input + 5 canned-question buttons; render result + collapsible "Show your work" panel; `[Add to morning brief]` button.
9. **`/limitations`** — three-column static page (assumption / why reasonable / risk).

Polish gates:

- Dark mode default.
- Inter or Geist font, 14px body.
- One accent color (green for $ saved); everything else neutral.
- No spinners; use shadcn Skeleton.
- No emojis, no glassmorphism, no gradients.

## 8. Phase 5 — Demo polish (last 90 min, all hands)

- Pre-cache LLM responses for the 5 canned `/ask` questions and the 3 hero Decision Drawer traces. Confirm offline demo works by toggling Wi-Fi off.
- Run backtest with locked config; record the resulting `$X preventable` and bake into the closing slide.
- Walk the 9-beat demo end-to-end three times. Time it. Cut beats 9b or 10 if over 7 minutes.
- Build the two slides: "How we scored ourselves" (rubric checklist) and "Path to Monday".
- Verify `start_all.sh` boots both servers cleanly from cold; restart laptop and re-run.
- Pre-write the closing line and rehearse it word for word.

## 9. Critical cuts (in order, if time slips)

1. `/ask` Tier 2 NL->SQL — keep Tier 1 only.
2. `/inbound` reroute — drop the screen, keep the data in `/limitations` as "future scope".
3. LLM extraction of transfer-request notes — pre-extract once, ship as static JSON, skip the live extraction module.
4. OTIF widget as a separate page — fold the per-customer score into the Decision Drawer only.
5. Dispute-Package Generator — keep the JSONL audit log, drop the XLSX builder.
6. The Hidden Inventory page — collapse to the header widget only.

If we cut all six, we still ship: Inbox + Decision Drawer + Rewind + Patterns + Limitations + closing slides. That ships the 5 required Prompt 3 components and all 5 deliverables.

## 10. Risks and mitigations

- **Vertex AI auth on demo laptop fails.** Mitigation: (a) service-account JSON committed to `backend/secrets/vertex-sa.json` on the demo laptop ahead of time and verified with a `vertexai.init()` smoke test in Phase 0; (b) every LLM call is cached in `state/llm_cache/`; offline mode reads from cache. Pre-warm cache before stage time. **Do not** rely on `gcloud auth application-default login` on demo laptop — too brittle; the SA file is the single source of truth.
- **Service account key is sensitive.** Mitigation: `backend/secrets/` is gitignored from day 1; the SA has only `roles/aiplatform.user` (no broader project access); rotate or delete the key after the hackathon.
- **Backtest dollar number is unflattering.** Mitigation: `config.yaml` has tunable parameters (penalty averages, OTIF weight, transfer cost multiplier). Calibrate to credible-but-honest values; document choices on `/limitations`.
- **DuckDB ingest crashes on a malformed XLSX.** Mitigation: schema_resolver soft-fails and surfaces warnings; loader continues with remaining files.
- **Frontend doesn't talk to backend due to CORS / port conflict.** Mitigation: validate the rewrite + CORS in Phase 0 smoke test before any other work.
- **Asian Ethnic spike model overfits.** Mitigation: it only feeds the demand-rate input; Limitations page calls out the elevated-safety-stock policy explicitly.

## 11. Success criteria

- `/api/health` shows all 11 source files ingested with row counts.
- Inbox renders >= 5 ranked decisions for today.
- Decision Drawer shows real tool trace from gemini-3.1-pro-preview.
- Rewind page shows a real dollar number > $200K with caveats.
- Patterns page renders all 5 panels with TPR toggle working.
- 9-beat demo runs in <= 7 minutes without a single backend hiccup.
- Closing slide states the dollar number, the labour number, and the path-to-Monday.
