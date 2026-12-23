# ADR-0005 — Vercel serverless now, long-lived backend host when realtime/workers require it

**Status:** Accepted · **Date:** 2026-12-23

## Context
Current config deploys everything to Vercel: static Vite build plus the
FastAPI app as a Python function (`api/index.py`, `maxDuration: 60`).
That is simple and cheap, but serverless constrains long-lived
WebSockets, caps execution duration (Gemini analyses can approach it),
makes in-memory state per-instance/ephemeral, and cannot run ARQ
background workers. Boardroom/discovery streaming and ingestion jobs
will stress exactly those limits.

## Decision
**Keep Vercel for the frontend and, initially, the backend function**,
with the transport cascade (WebSocket → HTTP → local engine) and
optional MongoDB/Redis providing durability/cache. **Move the backend
to a long-lived host** (e.g. Render, Railway, Fly.io, or a VM running
`uvicorn backend.main:app`) when any of these triggers fire: WebSocket
progress must be guaranteed, ARQ workers are required, or function
duration/cold starts measurably hurt analysis. The frontend then points
at the backend origin with a CORS allowlist. Options and limits are
detailed in [DEPLOYMENT.md](../DEPLOYMENT.md).

## Consequences
- Zero-ops start; honest limits documented rather than discovered live.
- Env vars (`GEMINI_API_KEY`, `GEMINI_MODEL`, `MONGODB_URI`, `REDIS_URL`,
  later `JWT_SECRET`, `CORS_ORIGINS`) must be set by the owner in the
  hosting dashboard — a deployment blocker until done, unverifiable
  from the repo.
- Code must stay host-agnostic: no Vercel-specific APIs in `backend/`,
  all state externalised or explicitly ephemeral.
- Live Redis/ARQ verification remains an open gate until a managed
  Redis and worker run are actually exercised.
