# BriefBuddy — Deployment & Operations

> Configuration in the tree is verified; **no live deployment, env-var
> set, or provisioned service is verified from this repository.**
> Deployment blockers are listed honestly at the end. See ADR-0005
> (hosting) and ADR-0006 (synthetic data only until Gemini approval).

## Environment variables

Set in the hosting dashboard (Vercel → Project → Settings → Environment
Variables, or the backend host's equivalent). **Never commit real values
to git, paste them in chat/issues, or put them in frontend code.**
`.env.example` documents the current four; copy it to `.env` for local
development only.

| Variable | Required | Read by (today) | Purpose / notes |
|---|---|---|---|
| `GEMINI_API_KEY` | No | `backend/gemini_client.py` | Enables Gemini agents + grounded Q&A. Without it: deterministic fallback, honestly labelled. Synthetic data only until billing/privacy approval (ADR-0006) |
| `GEMINI_MODEL` | No | `backend/gemini_client.py` | Model override; default `gemini-2.5-flash`, automatic fallback to `gemini-2.0-flash` on 404/400 |
| `MONGODB_URI` | No | `backend/store.py` | MongoDB connection string (db `briefbuddy`, collection `projects`). Without it: in-memory + localStorage only |
| `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN` (or `REDIS_URL`) | No | `backend/store.py` | Redis for analysis cache (1 h TTL) + progress pub/sub + rate limiting, via Upstash REST (preferred) or redis-py. Without either: skipped gracefully |
| `JWT_SECRET` | Planned | auth module (in-progress) | JWT signing secret; long random value, rotatable. **Not read by any code today** |
| `CORS_ORIGINS` | Planned | `backend/main.py` (planned change) | Comma-separated origin allowlist replacing today's `allow_origins=["*"]`. **Not read today** |

Local development:
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # optional; add GEMINI_API_KEY for AI path
uvicorn backend.main:app --reload --port 8000   # terminal 1
npm install && npm run dev                      # terminal 2, :5173, /api proxied
```

## Option A — Vercel only (current config)

`vercel.json`: Vite build (`npm run build` → `dist/`), Python function
`api/index.py` (`maxDuration: 60`), rewrites `/api/(.*)` → function,
everything else → SPA. Import the repo at vercel.com/new with root
directory = repository root, set env vars, deploy; pushes redeploy.

Honest limits of this option:
- **WebSockets:** long-lived sockets are constrained on serverless
  runtimes. The frontend cascade (WS → HTTP → local engine) covers
  failure, but live per-agent progress is not guaranteed. Verify on the
  actual plan/runtime before claiming it.
- **Function duration:** 60 s cap vs Gemini worst case (multiple calls,
  60 s per-call timeout) — slow analyses can be cut off; the HTTP
  fallback/local engine then completes the workflow with fallback output.
- **In-memory store is per-instance and ephemeral** — without
  `MONGODB_URI`, server-side projects vanish across instances/restarts.
  Browser `localStorage` still holds the user's copy.
- **No background workers** (ARQ) on serverless; no cron/long jobs.
- Cold starts add latency to the first analysis.

## Option B — Vercel frontend + long-lived backend host (recommended when realtime/workers matter)

Frontend stays on Vercel (static). FastAPI runs on a persistent host —
e.g. Render, Railway, Fly.io, or a small VM — via
`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, with the same env
vars plus `CORS_ORIGINS` set to the frontend origin (planned code change;
today CORS is `*`). The frontend API base must then point at the backend
origin (today `src/lib/api.js` uses same-origin `/api` — a config change
is required and is part of the frontend-shell work).

Benefits: durable WebSockets, ARQ workers beside the API, predictable
timeouts, single-instance memory semantics (still use MongoDB for
durability). Costs: a second service to operate, TLS/CORS care, cold
starts on free tiers.

## Data services

- **MongoDB Atlas (or equivalent):** create a least-privilege user
  scoped to the `briefbuddy` database, allowlist egress IPs where
  possible, enable provider backups, set `MONGODB_URI`. Create planned
  indexes from [DATABASE.md](DATABASE.md) when tenancy lands.
- **Managed Redis (e.g. Upstash):** set `UPSTASH_REDIS_REST_URL` + `UPSTASH_REDIS_REST_TOKEN` for the REST transport, or `REDIS_URL` (TLS `rediss://`
  preferred). Cache + pub/sub today; ARQ queues later need a separate
  key prefix/DB and the live-verification gate closed first.
- Verify with `GET /api/health`: `integrations.mongodb/redis`
  `configured` + `connected` true, `gemini.configured` as intended.
  Health returns booleans only — safe to expose, but consider
  restricting it once auth exists.

## Health checks, monitoring, alerting

- Liveness/readiness: `GET /api/health` (note: it pings Mongo/Redis when
  configured, 2 s timeouts — suitable as a readiness check; use a
  cheaper liveness path if the host polls aggressively).
- Planned (not present today): structured PII-safe logs
  ([SECURITY.md](SECURITY.md)), error reporting, uptime checks, alerts
  on 5xx rate, Gemini error/cost spikes, Redis/Mongo disconnects.

## Backups & recovery

- **MongoDB:** provider automated backups + point-in-time recovery where
  available; document retention. The ledger inside each project aids
  integrity checks after restore (`POST /api/ledger/verify`).
- **Redis:** cache/pub-sub only — no backup needed; loss = cold cache.
- **Browser localStorage:** user-side copy; not a backup strategy.
- **Recovery runbook (to drill — never drilled yet):** restore Atlas
  snapshot to a staging cluster → point staging `MONGODB_URI` at it →
  `GET /api/health` connected → spot-check projects + ledger verify →
  promote. Record drill date/results in MASTER_STATUS when done.
- Secrets recovery: re-issue Gemini key / DB credentials via providers;
  never recover from git history (secrets must never be there).

## Deployment blockers (outstanding gates)

1. **Vercel env vars** must be set by the project owner in the dashboard
   (`GEMINI_API_KEY` for the AI path; `MONGODB_URI`/`REDIS_URL` for
   durability/cache). Not verifiable from the repo.
2. **Backend host decision** (Option A vs B) — required for guaranteed
   WebSocket progress and any ARQ workers (ADR-0005).
3. **Live Redis/ARQ verification** — no live check has passed yet; do
   not claim background jobs or cross-instance progress.
4. **Gemini billing/privacy approval** — synthetic data only until
   recorded (ADR-0006). An open deployment with a live key also needs
   rate limiting/cost controls (SECURITY.md) before public exposure.
5. **Auth/RBAC** must land before real client data is stored
   server-side; until then the deployment is a public guest workspace.

## Release checklist

- [ ] `pytest tests/ -q` green with no env vars; `npm run build` green
- [ ] Env vars set in dashboard; `/api/health` integrations as intended
- [ ] Source labelling spot-checked (Gemini vs fallback) in the UI
- [ ] WebSocket progress verified on the chosen host, or fallback proven
- [ ] PDF export + ledger verify smoke-tested on the deployment
- [ ] MASTER_STATUS.md updated with what was actually verified
