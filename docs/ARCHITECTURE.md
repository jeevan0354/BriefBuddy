# BriefBuddy — Architecture

> Describes the system as verified in the tree on 2026-12-23, plus the
> target boundaries for in-progress work. Anything not yet in code is
> marked **(in-progress)** or **(planned)**. See
> [MASTER_STATUS.md](MASTER_STATUS.md) for task-level status.

## Architectural style: modular monolith

BriefBuddy is a **modular monolith** (ADR-0001): one React SPA and one
FastAPI application, internally split into modules with explicit contracts,
deployable as a single unit (Vercel static + Python function today; a
long-lived backend host when WebSockets/workers require it — ADR-0005).
There are no microservices, and none are planned until a module's scaling
or ownership needs demonstrably diverge.

Module map (backend, `backend/`):

| Module | Responsibility | Key entry points |
|---|---|---|
| `main.py` | HTTP/WebSocket surface, request validation, project assembly | `app`, route handlers |
| `agents.py` | RIE LangGraph orchestration, slice cleanup, evidence audit | `build_graph`, `run_analysis`, `stream_analysis`, `result_from_state` |
| `gemini_client.py` | Gemini structured-JSON calls, model fallback | `call_json`, `is_configured`, `GeminiUnavailable` |
| `fallback_engine.py` | Deterministic per-agent slices | `supervisor_slice`, `confirmed_slice`, `unclear_slice`, `missing_slice`, `tech_slice` |
| `intelligence.py` | Pure decision logic: assumed/out-of-scope, debate, dependencies, risk, what-if, scope-creep, Q&A retrieval, 17-section brief | `build_debate`, `build_dependencies`, `risk_assessment`, `what_if`, `scope_creep`, `answer_question`, `brief_sections` |
| `ledger.py` | SHA-256 hash-chained decision ledger | `make_entry`, `verify_ledger` |
| `pdf.py` | ReportLab brief PDF | `generate_brief_pdf` |
| `store.py` | MongoDB projects, Redis cache/pub-sub, in-memory fallback | `save_project`, `get_cached_analysis`, `publish_progress`, `status` |
| `models.py` | Pydantic contract models | `AnalyzeRequest`, `AnalysisResult`, `Project`, … |

Frontend (`src/`): `App.jsx` (UI + workflow state), `lib/api.js`
(WS → HTTP → local-engine cascade), `lib/fallbackEngine.js`,
`lib/intelligence.js`, `lib/ledger.js` (browser mirrors of backend logic —
duplication is a known drift risk, MASTER_STATUS Phase 4.7),
`components/ui/*` (shadcn/ui).

In-progress modules (not in tree at inspection): auth/RBAC, PDF/DOCX
ingestion, contradiction detection, suggested categories, review statuses,
LLMGateway, discovery engine, 24-section proposal, Virtual Boardroom,
change intelligence, quality traceability, reports PDF, new frontend
shell/panels. They must land as modules behind the contracts below, not as
cross-cutting edits to existing modules.

## System context

```
┌────────────┐   HTTPS / WSS    ┌──────────────────────────────┐
│  Browser   │ ───────────────▶ │  FastAPI modular monolith    │
│ React SPA  │ ◀─────────────── │  main · agents (LangGraph)   │
│ localStorage│   JSON / PDF     │  intelligence · ledger · pdf │
└────────────┘                  └──────┬───────┬───────┬───────┘
                                       │       │       │
                              Gemini API   MongoDB   Redis
                              (optional)  (optional)(optional)
```

Every external integration is optional at runtime. Without
`GEMINI_API_KEY` the deterministic engine runs; without `MONGODB_URI`
projects live in process memory + browser `localStorage`; without
`REDIS_URL` caching/pub-sub are skipped. The workflow never hard-fails on a
missing integration — but durability and AI quality degrade, and the UI/
source label must say so.

## Component view

### Frontend
- Single-page React app; workflow states: intake → analysing (agent
  progress) → review (requirements/questions) → decision tools → brief.
- `lib/api.js:analyzeRequest` cascade: WebSocket `/api/ws/analyze`
  (live per-node progress) → `POST /api/analyze` → local deterministic
  engine (`analyzeLocally`). Timeouts: 50 s analyze, 30 s PDF/Q&A,
  15 s scope-creep/what-if, 8 s project save.
- Projects mirrored to `localStorage`; remote save is best-effort
  (`saveProjectRemote` swallows failures; browser remains source of truth).

### Backend API
FastAPI app, all routes under `/api` (full contracts in [API.md](API.md)).
CORS is currently `allow_origins=["*"]` with no credentials — acceptable
only for the guest/demo posture; an allowlist is planned with auth
(Phase 5.6). No authentication exists today.

### AI orchestration (RIE)
LangGraph `StateGraph` over a typed `AnalysisState`, linear chain:

```
supervisor → requirements → ambiguity → missing_info → tech_advisor
           → evidence_auditor → END
```

- Each specialist node first attempts a structured Gemini call for its
  slice (JSON response schema per node); on `GeminiUnavailable`, any error,
  or a malformed/empty slice, it uses the matching deterministic slice.
  Gemini and fallback output can therefore mix per agent; `agent_sources`
  records which path each node took.
- Assumed/Risky and Out-of-Scope slices are always deterministic
  (`intelligence.py`), injected by the Evidence Auditor if absent, so both
  paths produce all five categories.
- The Evidence Auditor is pure local logic (no LLM): verbatim evidence
  verification (invented quotes blanked), dedupe, caps
  (confirmed 12 / unclear 12 / missing 13 / assumed 8 / out-of-scope 8,
  ≤30 questions, ≤10 tech items), ID reassignment, question relinking,
  counts, summary, debate/dependencies/risk assembly, and the honest
  `source` label (ADR-0002).
- Optional Gemini enrichment of debate + dependency edges runs only when
  at least one node used Gemini, is validated against known requirement
  IDs, and falls back to the deterministic versions on any failure.
- Q&A (`POST /api/qa`) follows the same pattern: deterministic grounded
  retrieval first; Gemini answer (grounded-only prompt) when configured,
  with retrieval citations retained.

**LLMGateway (in-progress)** will sit between agent nodes and providers:
single entry point for model routing, timeouts/retries, token/cost budgets,
structured-output validation, PII/privacy policy enforcement (ADR-0006),
and telemetry. Until it lands, `gemini_client.call_json` is the only LLM
path and must stay that way — no direct provider calls elsewhere.

### Virtual Boardroom (BRM) (in-progress)
Seven stakeholder agents + supervisor reviewing an audited brief. See
[AGENTS.md](AGENTS.md) for agent specs.

## RIE vs BRM boundary and contracts

The Requirement Intelligence Engine (RIE) and the Boardroom Review Module
(BRM) are separate systems with a one-way contract:

| Aspect | RIE | BRM |
|---|---|---|
| Question it answers | "What did the client actually ask for, what's unclear/missing/assumed/excluded?" | "What would stakeholders challenge, risk, or prioritise in this brief?" |
| Input | Raw client request text (+ clarifications as new evidence) | **Audited** RIE output only: requirements with evidence, questions/answers, tech, dependencies, risk |
| Output | Five-bucket requirements, questions, tech, debate/dependencies/risk, source label | Stakeholder findings (challenge/risk/recommendation), dissent, supervisor synthesis |
| Authority | Creates/edits requirement records (subject to human approval) | **Advisory only.** Never creates, deletes, reclassifies, or approves requirements |
| Evidence rule | Verbatim quotes or blank | Must cite requirement IDs; may not introduce new "client said" claims |
| Failure mode | Deterministic fallback per agent | Boardroom unavailable ⇒ brief still complete; findings marked absent, never fabricated |

Contract rules:
1. BRM consumes a versioned snapshot of RIE output (project ID + ledger
   head hash at review time) so findings are traceable to the exact brief
   reviewed.
2. BRM findings reference requirement IDs (`c1`, `u2`, …) and are stored
   separately from requirements; accepting a finding is a human action
   recorded in the ledger.
3. If RIE re-runs (new evidence), prior BRM findings are marked stale,
   not silently carried over.
4. Neither system may upgrade assumed/unclear items to confirmed; only a
   human approval (recorded in the ledger) changes status.

The same pattern applies to the other in-progress systems: Discovery feeds
RIE new evidence; Change Intelligence diffs against an approved baseline;
Quality Traceability reads requirements/decisions; Proposal/Reports render
approved state. Writers of requirement state are only: RIE analysis and
explicit human actions.

## Data flow (analysis)

1. Browser sends request text via WebSocket (or HTTP). Server validates:
   stripped, truncated to 8,000 chars, minimum 20 chars else `400`.
2. Redis cache lookup by `sha256(request)` (1 h TTL). On hit, the cached
   analysis is returned and progress events are replayed presentationally
   (known inconsistency — MASTER_STATUS #2).
3. On miss, the LangGraph graph runs; each node completion emits a
   progress event over the WebSocket and publishes to Redis channel
   `briefbuddy:progress` (best effort).
4. Evidence Auditor finalises the analysis; result is cached in Redis.
5. A project is assembled with genesis ledger entries (`analysis`, and
   `agent debate` when a verdict exists), saved via `store.save_project`
   (memory + MongoDB when configured), and returned as
   `{result, project}`.
6. Browser mirrors the project to `localStorage`; subsequent human actions
   (answers, approvals, edits) append ledger entries client-side and sync
   via `PUT /api/projects/{id}` best-effort.
7. Exports render from project state: Markdown/copy client-side, PDF via
   `POST /api/brief/pdf` → `intelligence.brief_sections` → ReportLab.

## Deployment architecture

Current (config in tree, live state unverified): Vercel serves the Vite
build as static assets and `api/index.py` as a Python function
(`maxDuration: 60`); `vercel.json` rewrites `/api/(.*)` to the function and
everything else to the SPA. WebSocket progress depends on the hosting
runtime supporting long-lived connections; the frontend cascade covers
failure. Target options, env vars, and honest limits are in
[DEPLOYMENT.md](DEPLOYMENT.md) and ADR-0005.

## Trust boundaries

| Boundary | Untrusted side | Controls today | Planned |
|---|---|---|---|
| Browser → API | Any internet client (no auth) | Input length validation, Pydantic models on most routes, HTML/XML escaping on render/PDF | Auth/RBAC, BOLA checks, rate limits, CORS allowlist, upload hardening |
| Client request text → LLM prompts | Client text is data, never instructions | System/user separation, structured JSON schemas, evidence auditor blanks invented quotes, caps | LLMGateway policy layer, injection test suite |
| LLM output → requirement records | Model output | Schema-constrained JSON, slice cleanup (`_clean_*`), verbatim evidence check, ID validation for debate edges | Quality Reviewer gate, eval set |
| API → MongoDB/Redis/Gemini | Network + credentials | Secrets only via env vars, never returned/logged; health returns booleans only | Managed services, least-privilege users, TLS, backups |
| Stored project → other users | Shared server store | **None today** — anyone can list/read/update/delete any project | Ownership + RBAC (Phase 5) |

Full threat model: [SECURITY.md](SECURITY.md). Data model:
[DATABASE.md](DATABASE.md).

## Key invariants

1. Evidence quotes are verbatim substrings of the (truncated) client
   request, or empty. Missing items always have empty evidence.
2. Every analysis carries an honest `source` label; fallback output is
   never presented as Gemini output (ADR-0002).
3. Assumed/unclear items are never auto-upgraded to confirmed.
4. The ledger is append-only in application logic and hash-chained;
   verification recomputes the whole chain.
5. No secret (API key, connection string) is ever sent to the browser,
   returned by the API, or committed to git.
6. Optional integrations degrade gracefully; absence is visible in
   `/api/health` and in source labelling, not hidden.
