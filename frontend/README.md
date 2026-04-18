# PoP Fulfillment Copilot - Frontend

Next.js 16 (App Router) + Tailwind 4 + shadcn/ui + Recharts + Framer Motion.

## Setup

```bash
npm install
./start.sh   # next dev on :3001 (proxies /api/* to backend :8001)
```

Set `BACKEND_URL` env var to override the rewrite target (defaults to `http://127.0.0.1:8001`).

## Layout

```
app/
  layout.tsx          global shell, fonts, providers
  page.tsx            / -> Inbox
  rewind/page.tsx
  patterns/page.tsx
  inbound/page.tsx
  otif/page.tsx
  holds/page.tsx
  ask/page.tsx
  limitations/page.tsx
components/
  ui/                 shadcn primitives
  InboxRow.tsx
  DecisionDrawer.tsx
  AgentTrace.tsx
  KpiBadge.tsx
  ...
lib/
  api.ts              fetch wrapper
  types.ts            mirror of backend pydantic models
```
