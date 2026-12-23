# BriefBuddy — Final Report

> **Evidence rule for this report:** every claim below is grounded in
> code, routes, or tests present in this repository at reconciliation
> time (2026-12-23). Where a capability is implemented but not
> verified live, the report says so explicitly. No metrics, results,
> screenshots, or deployments are claimed without evidence in the
> tree. Companion documents: [MASTER_STATUS.md](MASTER_STATUS.md)
> (phase status with evidence), [API.md](API.md) (39 endpoints),
> [DATABASE.md](DATABASE.md) (5 collections).

**Verified facts at a glance**

| Fact | Evidence |
|---|---|
| 39 API endpoints under `/api` (37 HTTP + 2 WebSockets) | Route decorators in `backend/main.py` + 5 sibling routers; FastAPI OpenAPI document lists the 37 HTTP routes |
| 64 backend tests passing | `pytest tests/ -q` → `64 passed` at reconciliation (15 + 23 + 14 + 10 + 2 across five test files), no external services configured |
| 5 MongoDB collections | `projects`, `users`, `refresh_tokens`, `sources`, `discovery_sessions` (`backend/store.py` + callers) |
| 7 requirement categories, 6 review statuses | `backend/models.py`, `backend/fallback_engine.py:REVIEW_STATUSES` |
| 17-section brief, 24-section proposal | `backend/intelligence.py:BRIEF_SECTION_TITLES`, `backend/proposal.py:SECTION_TITLES` |
| 6 RIE agents, 7 boardroom stakeholders + Supervisor | `backend/agents.py:build_graph()`, `backend/boardroom.py:AGENTS` |
| Live Gemini / MongoDB / Redis / ARQ | **Not verified** — mock-tested / fallback-tested only (DEC-OPEN-03 pending) |

---

## 1. Executive Summary

BriefBuddy is a multi-agent requirement-intelligence platform that
turns vague client requests into structured, evidence-backed project
briefs and proposals before development begins. A client message (or
an uploaded `.txt`/`.md`/`.pdf`/`.docx` document) is analysed by six
specialised LangGraph agents into seven requirement categories —
confirmed, unclear, missing, assumed/risky, out of scope,
contradictory and suggested — where every confirmed item carries an
evidence quote verified character-for-character against the client's
own words. A human then clarifies, reviews and approves; the system
supports that human with a guided discovery interview, a 24-section
proposal generator, a seven-stakeholder Virtual Boardroom, change
impact analysis, quality traceability, and a SHA-256 hash-chained
decision ledger that records who agreed to what.

Google Gemini is the intelligence layer across all six systems,
always through a centralised LLMGateway (retry/backoff, circuit
breaker, prompt-injection safeguards, structured-output and evidence
validation, token/cost metadata). Every Gemini path has a
deterministic fallback, and every output is labelled with the engine
that actually produced it. The product therefore completes its full
workflow with no API key, no database and no cache configured — and
never presents fallback output as AI output, never invents client
facts, and never grants human approval on a human's behalf.

The implementation is a modular monolith: a React + Vite + Tailwind
CSS + shadcn/ui frontend (11 views) and a Python FastAPI backend
(39 endpoints, two LangGraph graphs, Pydantic v2 contracts), with
optional MongoDB persistence (5 collections), Redis caching/pub-sub/
rate limiting, WebSocket progress streaming, Argon2id + JWT accounts
with RBAC alongside a fully functional guest mode, and ReportLab PDF
reports. The backend test suite (64 tests) passes with no external
services; Gemini paths are mock-tested. Honest limits: live Gemini
is unverified pending billing/privacy approval (DEC-OPEN-03,
synthetic data only), live MongoDB/Redis/ARQ are unverified,
TypeScript is deferred (ADR-0004), and browser visual QA is
outstanding. Section 27 states these limits in full.

## 2. Problem

Software projects routinely start from informal client messages:
*"We need a modern website for our bakery, customers should order
online and pay by UPI, please make it fast and launch soon."* Almost
every load-bearing word in such a message is undecided — what
"modern" means, how fast, by when, on which platform, with what
budget, who manages content, what happens with refunds, roles,
notifications, hosting and maintenance. These undecided items are
typically discovered during development, when changing them is most
expensive, and they are a leading cause of scope creep, delays and
disputes between clients and builders.

Existing practice does not close this gap well. Manual requirement
gathering depends on an experienced analyst asking the right
questions and writing everything down; generic AI chatbots summarise
fluently but invent facts, lose provenance, and produce no auditable
record of what the client actually said versus what the model
assumed. There is no structured separation between confirmed scope,
vague wording, missing decisions, risky assumptions, explicit
exclusions and outright contradictions — and no tamper-evident
record of the clarifications and approvals that turn a chat message
into an agreed baseline.

BriefBuddy addresses the pre-development phase specifically: extract
what was actually said (with verbatim evidence), surface what was
not said, ask the questions that change scope/cost/architecture, and
keep a human in control of every approval, with the whole history
hash-chained for later accountability.

## 3. Vision

A world where no project starts from an unexamined message: every
client request is converted, in minutes, into an evidence-backed
brief in which confirmed scope is quoted, ambiguity is questioned,
missing decisions are listed, assumptions are labelled, exclusions
are recorded, contradictions are confronted, and suggestions are
marked as suggestions. AI does the reading, structuring, challenging
and drafting; humans keep approval authority. The resulting brief,
proposal and decision ledger become the shared, auditable baseline
against which scope change is visible and priced as change — not
absorbed silently as rework.

Concretely, BriefBuddy is organised as six cooperating intelligence
systems — Requirement Intelligence, Interactive Discovery, Proposal
Generation, Virtual Boardroom, Change Intelligence, and Quality &
Accountability — over one shared evidence model, so that a finding
in any system (an unclear item, a boardroom concern, a change
impact) traces back to the same requirement IDs and the same
verbatim client evidence.

## 4. Objectives

1. **Evidence before fluency.** Every confirmed requirement quotes
   the client verbatim; quotes that do not exist in the request are
   blanked server-side. The system must never invent client facts,
   dates, budgets or approvals; unknowns stay `Pending/TBD`.
2. **Complete categorisation.** Separate confirmed, unclear,
   missing, assumed/risky, out-of-scope, contradictory and suggested
   items, each with clarification questions where a decision is open.
3. **Human approval authority.** Requirements start `Pending`;
   review statuses, proposal approval and scope-change acceptance are
   explicit named-human actions. AI and boardroom output is advisory.
4. **Guided discovery.** For thin or ambiguous inputs, interview the
   client over domain decision trees and analysis-derived knowledge
   gaps, adapted to plain or technical language, with provenance.
5. **Proposal-grade output.** Generate a 24-section proposal (and
   the original 17-section brief) from the audited analysis, with
   version history and PDF export.
6. **Adversarial review.** Subject the brief to seven stakeholder
   perspectives plus a supervisor in bounded rounds, preserving
   dissent and conditions.
7. **Change visibility.** Compute direct/indirect impact of scope
   changes over the dependency graph, compare versions, and show
   drift against the recorded baseline.
8. **Quality traceability.** Derive Definition of Done, acceptance
   criteria, test cases and a coverage matrix from confirmed/
   approved requirements only.
9. **Accountability.** Record analyses, answers, reviews, ingestion
   and approvals in a SHA-256 hash-chained ledger that can be
   verified on demand.
10. **Graceful degradation with honest labelling.** Gemini, MongoDB
    and Redis are optional; deterministic fallbacks complete the
    same workflow and are labelled as such everywhere.
11. **Access without a login wall, privacy with one.** Guest mode
    runs the full workflow; optional accounts add ownership, RBAC
    (owner/editor/viewer) and BOLA protection.

## 5. Target Users

- **Freelancers and small agencies** who receive informal client
  messages and need a defensible brief and proposal before quoting.
- **Startups and product teams** turning stakeholder requests into a
  scoped, prioritised baseline with open decisions made explicit.
- **Developers and tech leads** who need confirmed scope separated
  from assumptions before estimating, and impact analysis when scope
  changes mid-project.
- **Clients / product owners** answering plain-language clarification
  and discovery questions and approving what will actually be built.
- **QA and delivery roles** deriving acceptance criteria, test cases
  and traceability from the agreed baseline.

The interface assumes no account and no setup for the core flow
(guest mode), with plain/technical phrasing options in discovery for
non-technical clients. Until Gemini billing/privacy approval is
recorded (DEC-OPEN-03), the system is intended for synthetic or
non-sensitive request text when a Gemini key is configured; the
deterministic engine processes text entirely server-side without any
external call.

## 6. Functional Requirements

Implemented and wired (endpoint evidence in [API.md](API.md)):

| # | Requirement | Where |
|---|---|---|
| FR1 | Analyse a pasted client request (20–8,000 chars) into seven requirement categories with evidence, questions, features, tech recommendations, counts, debate, dependencies and risk | `POST /api/analyze`, `WS /api/ws/analyze`; `backend/agents.py` |
| FR2 | Ingest `.txt`/`.md`/`.pdf`/`.docx` uploads (≤5 MB, signature-checked) into exact text with offset chunks and immutable SHA-256 source records | `POST /api/ingest`; `backend/ingestion.py` |
| FR3 | Clarification Q&A: one-tap options or free-text answers per open item | Analysis workspace (`src/App.jsx`); questions in analysis result |
| FR4 | Human review per requirement: six statuses, inline edit, version history, ledger entry | `POST /api/projects/{id}/requirements/{req_id}/review` |
| FR5 | Project save/list/get/update/delete, scoped to owner/members/guest | `GET/POST/PUT/DELETE /api/projects…` |
| FR6 | Accounts (register/login/refresh/logout/me), guest mode, project members/invitations with roles | `POST /api/auth/…`, `GET /api/auth/me`, `POST/GET /api/projects/{id}/members` |
| FR7 | Guided discovery interview: domain trees, knowledge gaps, conditional follow-ups, literacy modes, answer provenance | `POST /api/discovery/sessions`, `GET …/{id}`, `POST …/{id}/answer` |
| FR8 | 24-section proposal: generate, regenerate one section, human-edit as new version, explicit human approval, retrieve stored proposal | `POST /api/proposal/generate`, `POST /api/proposal/section/regenerate`, `PUT /api/proposal`, `GET /api/proposal/{project_id}` |
| FR9 | Virtual Boardroom: 7 stakeholders + Supervisor, bounded rounds, verdict/conditions/unresolved issues, session retrieval, streamed progress | `POST /api/boardroom/sessions`, `GET …/{id}`, `WS /api/ws/boardroom` |
| FR10 | Change intelligence: impact (direct/indirect), version compare, scope-drift timeline | `POST /api/change/impact`, `POST /api/change/compare`, `POST/GET /api/change/drift` |
| FR11 | Quality generation: Definition of Done, acceptance criteria, test cases, traceability matrix, coverage | `POST /api/quality/generate` |
| FR12 | Decision tools: grounded Q&A with citations, Scope Creep Radar, What-If simulator, Risk & Readiness | `POST /api/qa`, `/api/scope-creep`, `/api/what-if`, `/api/risk` |
| FR13 | Exports: 17-section brief (copy/Markdown/PDF), proposal report PDF, boardroom report PDF, client-side Markdown exports | `POST /api/brief/pdf`, `POST /api/reports/proposal/pdf`, `POST /api/reports/boardroom/pdf`; `src/lib/exports.js` |
| FR14 | Ledger verification | `POST /api/ledger/verify` |
| FR15 | Health/integration status without secret disclosure | `GET /api/health` |

Explicitly **not** implemented: email sending (invitations activate
on register/login), password reset, account deletion, OCR for
scanned PDFs, idempotency keys, pagination, and any live-verified
Gemini/MongoDB/Redis/ARQ operation (see §27).

## 7. Non-functional Requirements

| Area | Requirement and how the code meets it |
|---|---|
| **Correctness / anti-hallucination** | Verbatim evidence verification in the Evidence Auditor and LLMGateway (`validate_evidence`); fabricated evidence refs rejected in proposal/boardroom/change/quality; structured JSON schemas for every LLM call; deterministic caps/dedupe/ID reassignment. |
| **Honesty** | `source`/`source_type` labelling on every AI output (ADR-0002); unknowns `Pending/TBD`; estimates labelled indicative with stated assumptions; cost metadata `null` unless price env vars are set. |
| **Availability / degradation** | No env var is required to run: Gemini → deterministic engine, MongoDB → in-memory, Redis → skipped/in-process, WebSocket → HTTP → browser-local engine. |
| **Security** | Argon2id password hashing; JWT access + rotating refresh with reuse detection; RBAC + BOLA (404 for invisible projects); rate limiting; CORS allowlist from env; security headers; upload hardening (magic bytes, zip-bomb/XXE guards); prompt-injection delimiters and instruction hierarchy; secrets only from env, never logged/returned. Detail in §22. |
| **Privacy** | Synthetic data only to Gemini until DEC-OPEN-03 clears (ADR-0006); PII-safe gateway logging (purpose/model/latency/tokens only, prompt/response bodies never logged); health endpoint returns booleans only. |
| **Performance** | Analysis cache (Redis, 1 h TTL) for repeat requests; per-agent fallback avoids retry storms; circuit breaker on repeated LLM failures; Gemini call timeout 60 s with model fallback. No load-test evidence exists — no throughput/latency figures are claimed. |
| **Scalability** | Modular monolith (ADR-0001) deployable as one Vercel project; durable multi-instance operation requires MongoDB/Redis and a long-lived backend host for WebSockets/workers (ADR-0005) — provisioned operation is not verified. |
| **Maintainability** | One module per system (`agents`, `discovery`, `proposal`, `boardroom`, `change`, `quality`, `ingestion`, `auth`, `llm_gateway`, `store`, `ledger`, `pdf`); Pydantic contracts; ADRs for load-bearing decisions; frontend mirrors of backend engines are a known drift risk (§27). |
| **Usability** | No-login core flow; 11-view shell with keyboard-operable navigation (`aria-current`); plain/technical discovery phrasing; source badges on AI output. No accessibility audit or visual QA evidence exists (§26–27). |
| **Auditability** | SHA-256 hash-chained ledger per project; per-requirement version history; discovery answer provenance; proposal/boardroom version and session records. |

## 8. System Architecture

BriefBuddy is a modular monolith (ADR-0001): one React single-page
application and one FastAPI application, with distinct internal
subsystems communicating through validated contracts (Pydantic
models and plain JSON dicts) rather than network boundaries. The two
agent subsystems — the Requirement Intelligence Engine (RIE) and the
Boardroom Review Module (BRM) — are separate LangGraph graphs in
separate modules (`backend/agents.py`, `backend/boardroom.py`); the
boardroom consumes audited analysis output and never mutates
confirmed scope.

```
Browser (React + Vite + Tailwind + shadcn/ui, JSX)
  AppShell (11 views) · panels · lib/{api,auth,http,source,exports,
  fallbackEngine,intelligence,ledger} · localStorage mirror
        │  HTTPS JSON / multipart / WebSocket (Bearer or X-Guest-Id)
        ▼
FastAPI backend (backend/main.py + 5 sibling routers, 39 endpoints)
  middleware: CORS allowlist · security headers · correlation IDs
  auth/access: Argon2id + JWT, RBAC, BOLA guard, rate limiting
  ┌──────────────────────────────────────────────────────────────┐
  │ RIE graph (agents.py)      Discovery (discovery.py)          │
  │ Proposal (proposal.py)     Boardroom graph (boardroom.py)    │
  │ Change (change.py)         Quality (quality.py)              │
  │ Ingestion (ingestion.py)   Intelligence (intelligence.py)    │
  │ Ledger (ledger.py)         PDF reports (pdf.py, ReportLab)   │
  └──────────────────────────────────────────────────────────────┘
        │                         │                      │
        ▼                         ▼                      ▼
  LLMGateway ──► Gemini     Store (store.py)       Jobs (jobs.py)
  (llm_gateway.py →         MongoDB (5 coll.)      ARQ on Redis,
   gemini_client.py)        or in-memory;          in-process
  deterministic fallback    Redis cache/pub-sub/   fallback
  per system                rate-limit or skipped
```

Key architectural rules, enforced in code:

- **One LLM entry point.** Every Gemini call routes through
  `backend/llm_gateway.py` (directly, or via
  `backend/intelligence.py:llm_structured`), so retry, circuit
  breaking, injection safeguards, schema validation, evidence
  validation and token/cost metadata behave identically everywhere.
- **Deterministic floor.** Every system computes a complete
  deterministic result first or in parallel; Gemini enriches or
  replaces slices only after validation. Failure of any LLM call
  degrades that slice, never the workflow.
- **Evidence contract.** Requirement IDs and verbatim quotes are the
  shared currency: proposal sections, boardroom findings, change
  impacts, quality items and Q&A citations all reference audited
  requirement IDs, and references to non-existent IDs are rejected.
- **Human authority boundary.** No agent approves scope, grants
  proposal approval, or accepts a scope change; those are explicit
  API actions by a named human, recorded in the ledger/version
  history.
- **Optional infrastructure.** MongoDB, Redis and Gemini are each
  independently optional with labelled fallbacks; the same code runs
  on a laptop, in tests, and on Vercel serverless.

## 9. Tech Stack

Main stack first, as built:

| Layer | Technology | Notes (evidence) |
|---|---|---|
| Frontend | **React 18.3 · Vite 6 · Tailwind CSS 3.4 · shadcn/ui** (Radix Slot/Tabs) + Lucide icons | `package.json`, `components.json` (`"tsx": false`), `tailwind.config.js`, `vite.config.js` (`@` alias, `/api` dev proxy with WebSocket) |
| Frontend language | JSX/JavaScript | TypeScript deferred, ADR-0004 |
| Backend | **Python 3.12 · FastAPI · Pydantic v2** | `.python-version`, `backend/main.py`, `backend/models.py`, `requirements.txt` (`fastapi>=0.115`, `pydantic>=2.9`, `uvicorn[standard]`) |
| Agent orchestration | **LangGraph** (`langgraph>=0.2.60`, `langchain-core`) | Two `StateGraph`s: RIE (6 nodes) and Boardroom (4 nodes) |
| AI | **Google Gemini API** via centralised LLMGateway | `backend/llm_gateway.py`, `backend/gemini_client.py` (default model `gemini-2.5-flash`, fallback `gemini-2.0-flash`, structured JSON, temperature 0.3); mock-tested only |
| Database | **MongoDB** (`pymongo`) — optional | 5 collections; in-memory fallback (`backend/store.py`) |
| Cache/coordination | **Redis** (`redis`) — optional | Analysis cache, progress pub/sub, rate limiting; ARQ (`arq`) background jobs optional |
| Real-time | **WebSockets** (`websockets`) | `WS /api/ws/analyze`, `WS /api/ws/boardroom` |
| Auth/integrity | **Argon2id** (`argon2-cffi`), **JWT HS256** (`PyJWT`), **SHA-256** ledger | `backend/auth.py`, `backend/ledger.py` |
| Ingestion | `pypdf`, `python-docx`, `python-multipart` | `backend/ingestion.py` |
| PDF | **ReportLab** | `backend/pdf.py` (brief/proposal/boardroom) |
| HTTP client | `httpx` | Gemini API calls; also the test client transport |
| Tests | `pytest` + FastAPI `TestClient` | `requirements-dev.txt`, `tests/` (64 tests) |
| Deployment | **Vercel** (static Vite build + Python function) | `vercel.json`, `api/index.py` |

## 10. Database Architecture

Storage is tiered so that no tier is mandatory (full detail in
[DATABASE.md](DATABASE.md)):

- **MongoDB** (database `briefbuddy`, when `MONGODB_URI` is set):
  five collections — `projects` (full project documents including
  embedded proposal/boardroom/ledger/members), `users`,
  `refresh_tokens`, `sources` (immutable ingested documents), and
  `discovery_sessions`. Documents are keyed by `id` (stored as
  `_id`), written whole-document upsert, last write wins. No
  application indexes are created; no MongoDB-side schema validation
  is configured.
- **In-process memory** (always): dual-write mirror and fallback for
  every collection, plus the boardroom session cache. Ephemeral and
  per-instance — on serverless hosting, durable storage requires
  MongoDB.
- **Redis** (when `REDIS_URL` is set): analysis cache
  (`briefbuddy:analysis:<sha256>`, 1 h TTL), progress pub/sub
  (`briefbuddy:progress`), rate-limit fixed-window counters, and the
  optional ARQ job queue.
- **Browser `localStorage`**: project mirror
  (`briefbuddy.projects.v1`), guest ID (`briefbuddy.guestId.v1`),
  auth tokens (`briefbuddy.auth.v1`).

Embedding is deliberate: proposal versions, boardroom sessions,
requirement versions, members and the ledger live inside the project
document, so a project is one self-contained auditable artefact and
guest/stateless flows can carry it in API payloads. Quality and
change results are computed statelessly and not persisted. Live
MongoDB/Redis operation is unverified; all storage behaviour above
is verified on the in-memory fallbacks by the test suite.

## 11. AI Agent Architecture

BriefBuddy's agents are specialised, schema-constrained and
evidence-bound. Two LangGraph graphs structure the multi-agent work,
and a centralised gateway mediates every LLM call.

**RIE graph** (`backend/agents.py:build_graph`, linear, six nodes):
`supervisor → requirements → ambiguity → missing_info →
tech_advisor → evidence_auditor → END`. Shared typed state
(`AnalysisState`) carries the request, title/summary/features,
requirements, questions, tech, counts, debate, dependencies, risk,
source labelling, per-agent sources, LLM call metadata and progress.
The first five nodes are LLM-capable: each attempts a structured
Gemini slice through the gateway and falls back to its deterministic
slice (`backend/fallback_engine.py`) on unavailability, error, or a
malformed/empty slice. The Evidence Auditor is pure local logic — no
LLM — and is the integrity gate for the whole pipeline (§12).

**Boardroom graph** (`backend/boardroom.py:build_boardroom_graph`,
four nodes): `review → challenge → re_evaluate → supervisor → END`,
bounded by construction (one round of each; timeline capped at 40
events). Seven stakeholder agents review independently (Gemini via
the gateway with deterministic rule-based reviews as fallback), a
deterministic challenge round pairs stakeholders against each other
on evidence-backed triggers, scores are re-evaluated, and a separate
Supervisor consolidates the verdict (§15).

**LLMGateway** (`backend/llm_gateway.py`): the single entry point
for Gemini. It prepends an instruction-hierarchy guard, wraps
untrusted client/project text in data-only delimiters (neutralising
delimiter escapes), detects common prompt-injection patterns,
validates output against the requested Pydantic model or JSON
schema, blanks evidence quotes that are not verbatim substrings of
the source text, retries transient failures (408/429/5xx/network)
with exponential backoff and jitter, opens a circuit breaker after
repeated failures (default threshold 5, cooldown 30 s, both
env-tunable), and returns metadata: source, provider, model,
purpose, attempts, latency, provider token usage when reported
(otherwise labelled character-based estimates), and cost only when
price env vars are configured. Logging is PII-safe: purpose, model,
latency and token counts only.

**Gemini client** (`backend/gemini_client.py`): structured-JSON
`generateContent` calls (`responseMimeType: application/json` +
`responseSchema`, temperature 0.3, 60 s timeout), API key only from
`GEMINI_API_KEY`, model from `GEMINI_MODEL` (default
`gemini-2.5-flash`) with `gemini-2.0-flash` fallback on 404/400.
Every failure raises `GeminiUnavailable`, which callers convert into
labelled deterministic fallback.

**Shared agent rules:** never invent client facts; evidence quotes
verbatim or empty; structured output only; client text is data, not
instructions; deterministic fallback for every slice; caps and
cleanup on all outputs; no agent approves scope; synthetic data only
to the LLM until DEC-OPEN-03 clears. Agent specifications are in
[AGENTS.md](AGENTS.md). All Gemini behaviour described here is
mock-tested; no live Gemini call is verified (§27).

## 12. RIE — Requirement Intelligence Engine

The RIE (`backend/agents.py`, `backend/fallback_engine.py`,
`backend/intelligence.py`) converts a raw request into the audited
analysis every other system consumes.

- **Supervisor** scopes the request: title, summary, detected
  features (deterministic feature regexes in the fallback).
- **Requirements** extracts confirmed scope sentence by sentence,
  each item with a verbatim evidence quote.
- **Ambiguity** flags vague wording (modern, fast, soon, simple,
  cheap, …; 11 deterministic patterns) and converts each flag into a
  clarification question with options.
- **Missing Info** checks 13 decisions clients commonly omit
  (deadline, budget, platform, users, auth, payments, design,
  integrations, content, admin, notifications, hosting,
  maintenance); a check fires only when its pattern is absent.
- **Tech Advisor** recommends a stack matched to detected features
  (payments → gateway + webhooks, booking → notifications, …),
  capped at 10 items.
- **Evidence Auditor** injects the deterministic assumed/risky
  (10 implication rules), out-of-scope (deferral/exclusion patterns),
  contradictory (both-sides-stated rules, both quotes verbatim) and
  suggested (derived from missing/assumed items, labelled as
  suggestions) slices; blanks any evidence quote that is not a
  verbatim substring; forces missing/suggested evidence empty;
  dedupes by type + normalised title; enforces caps (confirmed 12,
  unclear 12, missing 13, assumed 8, out-of-scope 8, contradictory 8,
  suggested 6; ≤40 questions; title ≤140 chars, detail ≤500,
  evidence ≤400, question ≤240, ≤4 options); reassigns IDs
  (`c/u/m/a/o/x/s` + counter, questions `q1…`); relinks questions and
  drops questions attached to confirmed/dropped items; assembles the
  Debate Arena, dependency/provenance graph and Risk & Readiness
  assessment deterministically (with validated Gemini enrichment of
  debate/edges when available); and sets the honest source label:
  `source_type` is `gemini` only when every LLM node used Gemini,
  `mixed` when some did, `deterministic` when none did.

Each requirement carries `type`, legacy `status`, human
`review_status` (six values), `version`/`versions[]` history and a
per-item `source`. Human review
(`POST /api/projects/{id}/requirements/{req_id}/review`) appends a
version record and a ledger entry per transition. The same
deterministic logic is mirrored in the browser
(`src/lib/fallbackEngine.js`, `src/lib/intelligence.js`) so analysis
completes even with the backend unreachable; the mirror has no
parity tests and can drift (§27).

## 13. Interactive Discovery

Discovery (`backend/discovery.py`, `DiscoveryPanel.jsx`) interviews
the client when the initial request is thin, ambiguous, or simply
worth deepening. A session combines three question sources, in ask
order: Gemini-generated domain questions when available (tailored to
the analysis, capped and deduped), a domain decision tree, and
knowledge gaps derived from the analysis.

- **Decision trees** exist for ecommerce, booking, SaaS, mobile,
  portfolio, enterprise and a generic `other` domain (aliases
  accepted; unknown domains use `other`). Each node has plain and
  technical phrasing (literacy adaptation), answer options,
  priority, rationale, and optional conditions — e.g. payment-method
  follow-ups only when online payments were chosen, per-location
  rules only for multi-location booking.
- **Knowledge gaps** are extracted from contradictory/missing/
  unclear/assumed/suggested requirements with category priorities
  (100/80/65/50/30), suppressing duplicates, already-answered items,
  confirmed/out-of-scope items, and items a human already
  Accepted/Approved/Rejected.
- **Sessions** persist (`discovery_sessions` collection or memory),
  scoped to the creating user/guest, with progress
  (answered/total/percent), next question, unresolved queue and full
  answer provenance (who, when, source, question source, ambiguity
  flag for hedged answers). Each answer returns a ledger-ready event;
  when linked to a project, a `discovery answer` entry is appended
  to that project's ledger.
- **Gemini adaptation:** generated questions and follow-ups route
  through the LLMGateway with structured output (plain + technical
  phrasing, 2–4 options, rationale, priority), capped at 8 Gemini
  questions per session, never repeating answered questions; any
  failure leaves the deterministic queue running, labelled as such.
  Mock-tested (`test_discovery_gemini_questions_and_adaptation_mocked`).

## 14. Proposal Generation

The proposal system (`backend/proposal.py`, `ProposalPanel.jsx`)
produces a 24-section, evidence-backed proposal from the audited
analysis: Executive Summary, Project Overview, Objectives, Target
Users, Confirmed Requirements, Unclear Items, Missing Information,
Contradictions, Technical Recommendations, Functional Scope,
Non-functional Requirements, Architecture, Dependencies, Risks,
Security/Privacy, Client Responsibilities, Deliverables Checklist,
Timeline, Budget/Cost Assumptions, Acceptance Criteria, Definition
of Done, Outstanding Decisions, Boardroom Results, and Human
Approval Status.

Sections are built deterministically from real analysis data first —
stated deadlines/budgets are quoted from answers/evidence when they
exist and remain `Pending/TBD` when they do not — then enriched by
Gemini through the gateway when configured. Each section is labelled
`source: "gemini"|"deterministic"` with validated `evidence_refs`; a
Gemini section citing only fabricated evidence is rejected in favour
of the deterministic text, and the human-approval section is never
LLM-written. Individual sections can be regenerated
(`POST /api/proposal/section/regenerate`); human edits create new
versions (`PUT /api/proposal`) with full history retained in the
payload and, when persistable, embedded in the stored project
(`proposal`, `proposal_versions`). Approval starts `Pending` and
changes only via an explicit `human_approval` payload naming a human
(`approved_by`); the approval section cannot be free-edited into an
approval. The earlier 17-section brief remains available alongside
(copy, Markdown, `POST /api/brief/pdf`), and the full proposal
exports as a ReportLab report PDF (§20–21). Gemini proposal paths
are mock-tested, including fabricated-evidence rejection.

## 15. Virtual Boardroom

The Virtual Boardroom (`backend/boardroom.py`, `BoardroomPanel.jsx`)
subjects the audited brief to adversarial stakeholder review. Seven
agents — Project Manager, Technical Architect, Business/Financial
Analyst, Security/Privacy, QA, UX/End-User, Client Representative —
review independently, each producing strengths, concerns, missing
decisions, evidence references and a 0–100 readiness score from
their mandate. Deterministic rule-based reviews are always computed
from the analysis signals (category counts, unanswered questions,
deadline/budget presence, sensitive-scope detection); Gemini reviews
replace them per-agent only after evidence validation, and an agent
citing only fabricated IDs/quotes falls back to its deterministic
review.

The bounded LangGraph flow is: independent review → one
challenge/response round (deterministic pairings, e.g.
Security/Privacy challenging the Technical Architect when accounts/
payments/personal data are in scope; QA challenging the Project
Manager on unmeasurable unclear items) → re-evaluation (challenged
agents with open concerns revise scores down; open decisions are
acknowledged, not resolved) → Supervisor consolidation. The
Supervisor — a separate agent — issues an advisory verdict
(`Approved`, `Approved with conditions`, `Needs revision`,
`Not ready`) with conditions and unresolved issues. A guardrail
downgrades a Gemini `Approved` to `Approved with conditions`
whenever unclear/missing/contradictory items, unanswered questions,
or zero confirmed requirements remain. Every session carries its
timeline (≤40 events), per-agent source labels, LLM metadata, the
advisory disclaimer, and `human_approval_status: "Pending"` — the
boardroom never grants approval, promises dates, quotes costs, or
mutates scope. Sessions stream over `WS /api/ws/boardroom`, persist
embedded in the project, and export as a boardroom report PDF.
Gemini boardroom paths are mock-tested, including the supervisor
guardrail and fabricated-agent fallback.

## 16. Change Intelligence

Change intelligence (`backend/change.py`, `ChangePanel.jsx`) makes
scope change visible and analysable against the recorded baseline:

- **Impact analysis** (`POST /api/change/impact`): a change
  (`add|remove|modify|defer|clarify`, by requirement ID or matched
  from a description) is propagated over the dependency graph —
  `depends-on` edges propagate from dependency to dependent,
  `conflicts-with`/`derived-from` both ways — computing direct and
  indirect (transitive-closure) affected requirements with depth,
  via-edge and path for each. Affected features and deliverables are
  derived from the affected set. Estimates are deterministic and
  labelled indicative with stated assumptions: effort units by
  category weight, a timeline range (1 unit ≈ 0.5–1.5
  developer-days), scope-delta percent, and risk level; cost is
  expressed as relative scope change only — `currency_amount` is
  `null` with a `Pending/TBD` note, never an invented figure. A
  What-If cross-check is included when the change matches a known
  toggle. Gemini may enrich the narrative but can only cite computed
  affected IDs; citing only non-affected IDs rejects the narrative.
- **Version compare** (`POST /api/change/compare`): field-level diff
  of requirements, questions and proposal sections, feature
  additions/removals, and count deltas between two project versions.
- **Scope drift** (`POST/GET /api/change/drift`): a timeline built
  only from recorded ledger entries, proposal versions and boardroom
  sessions, with baseline (confirmed/approved) counts and drift
  indicators (assumed items as drift candidates; deferred items
  whose re-addition is visible change).
- **Scope Creep Radar and What-If** (`POST /api/scope-creep`,
  `POST /api/what-if`, in `backend/intelligence.py`): new client
  messages are split and matched against the baseline
  (already-covered vs out-of-baseline vs previously-deferred), and
  eight scope toggles project scope/complexity/readiness deltas with
  new dependencies listed.

Approving a scope change remains a human decision; impact output is
advisory. Gemini change paths are mock-tested.

## 17. Quality Intelligence

The quality system (`backend/quality.py`, `QualityPanel.jsx`)
derives testability artefacts from confirmed or human-approved
requirements only — unclear/missing/assumed items are reported as
uncovered with the reason, never silently turned into test
obligations:

- **Definition of Done:** five standing criteria (implementation
  verified against acceptance criteria; generated tests human-
  reviewed and passing; traceability reviewed; open items resolved/
  deferred/removed, none silently built; human approval recorded),
  extendable by validated Gemini proposals.
- **Acceptance criteria** (`AC-<req>`) and **test cases**
  (`TC-<req>-<n>`, functional + negative per requirement
  deterministically; functional/negative/edge from Gemini) with
  concrete steps and expected results grounded in the requirement
  text and evidence.
- **Traceability matrix:** one row per requirement with eligibility,
  criterion IDs, test IDs and coverage status
  (`covered|uncovered|not_eligible`).
- **Coverage math:** deterministic and auditable —
  `coverage_percent = covered eligible / eligible × 100`, plus
  overall coverage across all requirements, with the formula
  returned in the payload.
- Gemini items citing ineligible requirement IDs are rejected and
  counted (`rejected_gemini_items`); deterministic items fill gaps so
  coverage never depends on model completeness. Every generated item
  is `status: "pending_review"` and advisory — generated tests are
  drafts for human review, not executed results. Mock-tested for the
  Gemini path; coverage math is directly tested
  (`test_quality_traceability_coverage_math`).

## 18. Accountability

Accountability is the record that lets any participant answer "who
agreed to this, when, based on what evidence":

- **SHA-256 hash-chained ledger** (`backend/ledger.py`,
  `src/lib/ledger.js`): every project carries an append-only chain
  (genesis `prevHash: "GENESIS"`; payload
  `[index, ts, action, detail, prevHash].join("|")`). Entries are
  appended for analysis (with category counts and source type),
  debate outcome (with dissent), requirement reviews (status
  transition, reviewer, version), source ingestion (filename,
  format, chars, SHA-256 prefix, duplicate flag) and discovery
  answers (question, answer, who, ambiguity flag, question source).
  `POST /api/ledger/verify` recomputes the chain and reports the
  first broken index. The chain is tamper-evident, not tamper-proof:
  it is unsigned, so wholesale recomputation by someone with write
  access is possible — stated plainly in the docs and UI copy.
- **Version histories:** per-requirement `versions[]` on every human
  review; proposal `history`/`proposal_versions` on every generate/
  edit; boardroom sessions retained on the project.
- **Provenance:** verbatim evidence quotes, ingested-source SHA-256
  records with exact chunk offsets, discovery answer provenance,
  per-section/per-agent source labels and evidence refs, LLM call
  metadata (purpose, model, attempts, latency, tokens; cost only
  when configured).
- **Human authority:** proposal approval, requirement review
  statuses and scope-change acceptance are named-human actions;
  AI/boardroom verdicts are advisory and labelled; dissent from the
  Debate Arena and boardroom conditions/unresolved issues are
  preserved rather than averaged away.
- **Access accountability:** ownership and membership are recorded
  on the project (`owner_id`, `members[]` with inviter and
  timestamp); viewers cannot persist changes over stored projects.

## 19. Frontend

The frontend is a React 18 + Vite 6 + Tailwind CSS 3.4 + shadcn/ui
single-page application in JSX/JavaScript (TypeScript deferred,
ADR-0004), with Lucide icons and a dark bento-grid design.

- **Shell and views** (`src/components/AppShell.jsx`): responsive
  sidebar/top-bar navigation over 11 views — Dashboard, Projects,
  Analysis, Discovery, Proposal, Boardroom, Change, Quality, Ledger,
  Reports, Settings — plus an Auth view; guest-or-account identity
  and a live Gemini-availability pill derived from `GET /api/health`
  (unknown/unreachable states labelled, never dressed up as healthy).
- **Analysis workspace** (`src/App.jsx`, 1,832 lines): request
  input/upload, live per-agent progress, seven-category requirement
  tiles with filters, clarification Q&A, inline edit and review
  statuses, and tabs for Requirements, Debate, Dependencies,
  Decision Tools (Q&A/What-If/Scope Creep/Risk), Ledger and Brief.
- **Panels** (`src/components/*.jsx`): Dashboard/Projects (numbers
  computed from the user's actual saved projects — no placeholder
  metrics), Discovery, Proposal, Boardroom, Change, Quality, Ledger,
  Reports, Settings, Auth, and shared primitives (`shared.jsx`:
  source badges, AI-suggestion vs human-approved markers, honest
  loading/empty/error states).
- **Client logic** (`src/lib/`): `api.js` (analysis via WebSocket →
  REST → local engine; all system endpoints), `http.js` (guest ID,
  Bearer tokens, one refresh attempt on 401), `auth.js`, `source.js`
  (conservative Gemini-vs-fallback classification — Gemini is claimed
  only when the API explicitly reports it), `exports.js` (labelled
  client-side Markdown exports; a failed PDF request never silently
  becomes a "PDF"), `fallbackEngine.js`/`intelligence.js`/`ledger.js`
  (browser mirrors of the backend engines).
- **State:** projects mirrored in `localStorage`
  (`briefbuddy.projects.v1`) as the browser source of truth, with
  remote save attempted and failures swallowed; guest ID and auth
  tokens persisted alongside.

No frontend unit/component tests, browser end-to-end tests,
accessibility audit, or screenshot evidence exist in the tree
(§26–27); frontend correctness evidence is the production build
output (`dist/`) and the backend API contract tests.

## 20. Backend

The backend is a Python 3.12 FastAPI modular monolith
(`backend/`, 20 modules). `backend/main.py` owns the core routes,
middleware (CORS allowlist from env, security headers, correlation
IDs), the standard error shape and exception handlers, and includes
five sibling routers (`proposal`, `boardroom`, `change`, `quality`,
`pdf`) defensively at startup. Subsystem modules: `agents` (RIE
graph), `boardroom` (BRM graph), `discovery`, `proposal`, `change`,
`quality`, `ingestion`, `intelligence` (decision tools + LLM routing
helper), `fallback_engine` (deterministic slices), `llm_gateway` +
`gemini_client`, `auth` + `access` (identity/RBAC/BOLA/rate
limiting), `store` (MongoDB/Redis/memory), `jobs` (optional ARQ),
`ledger`, `pdf` (ReportLab), `models` (Pydantic v2 contracts).

Design properties: every external integration is optional and
degrades gracefully; stateless payload endpoints are guarded against
stored projects when referenced (`access.guard_project`) so guest
flows and account privacy coexist; viewers can compute but never
persist; ownership fields cannot be spoofed through upsert or
payload ACLs (`access.stamp_ownership`); unhandled errors return a
generic 500 with a correlation ID and no internals. The Vercel
entrypoint (`api/index.py`) exports the same ASGI app; locally the
backend runs under Uvicorn with the Vite dev server proxying `/api`
(including WebSockets).

## 21. API Design

The API exposes **39 endpoints under `/api`** — 37 HTTP routes and 2
WebSockets — documented endpoint-by-endpoint in [API.md](API.md) and
summarised here by group:

| Group | Endpoints |
|---|---|
| Health | `GET /api/health` |
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me` |
| Analysis & projects | `POST /api/analyze`, `GET /api/projects`, `GET/PUT/DELETE /api/projects/{id}`, `POST/GET /api/projects/{id}/members`, `POST /api/projects/{id}/requirements/{req_id}/review` |
| Ingestion & discovery | `POST /api/ingest`, `POST /api/discovery/sessions`, `GET /api/discovery/sessions/{id}`, `POST /api/discovery/sessions/{id}/answer` |
| Ledger, brief, decision tools | `POST /api/ledger/verify`, `POST /api/brief/pdf`, `POST /api/qa`, `POST /api/scope-creep`, `POST /api/what-if`, `POST /api/risk` |
| Proposal | `POST /api/proposal/generate`, `POST /api/proposal/section/regenerate`, `PUT /api/proposal`, `GET /api/proposal/{project_id}` |
| Boardroom | `POST /api/boardroom/sessions`, `GET /api/boardroom/sessions/{id}` |
| Change & quality | `POST /api/change/impact`, `POST /api/change/compare`, `POST/GET /api/change/drift`, `POST /api/quality/generate` |
| Reports | `POST /api/reports/proposal/pdf`, `POST /api/reports/boardroom/pdf` |
| WebSockets | `WS /api/ws/analyze`, `WS /api/ws/boardroom` |

Design conventions: JSON in/out (multipart for ingest, PDF bytes for
reports); optional Bearer auth with guest mode and `X-Guest-Id`
scoping; RBAC/BOLA with 404-for-invisible semantics; a single error
shape `{error, code, correlation_id[, details]}`; rate limiting on
auth/analyze scopes with `429` + `Retry-After`; Pydantic v2 request
models with `422` validation detail; source labelling
(`source`/`source_type` + LLM metadata) on every AI output; explicit
input limits (request 20–8,000 chars, upload 5 MB, answer 2,000
chars). WebSockets send progress events then one terminal
result/final/error event. Known absences, stated honestly: no
idempotency keys (analyze creates a project per call), no pagination
or optimistic concurrency, no email/password-reset/account-deletion
endpoints. FastAPI's built-in `/docs`/`/redoc`/`/openapi.json` exist
but are not a supported contract.

## 22. Security

Threat model and controls are detailed in [SECURITY.md](SECURITY.md);
the implemented controls, each with test evidence in
`tests/test_security.py` / `tests/test_platform.py`, are:

- **Authentication:** Argon2id password hashing (labelled scrypt
  fallback only if the library is absent); JWT HS256 access tokens
  (default 900 s) and rotating refresh tokens (default 7 days) with
  family-based reuse detection — presenting a rotated/revoked token
  revokes the family. `JWT_SECRET` comes only from the environment;
  without it an insecure dev fallback is used and `/api/health`
  reports that fact. Identical login errors prevent account
  enumeration. No cookies are used for auth, so classic CSRF does not
  apply; a present-but-invalid Bearer token is a 401, never a silent
  guest.
- **Authorisation:** per-project roles (owner/editor/viewer);
  viewers read-only; owner-only delete and member management;
  BOLA protection returning 404 for projects/sessions the caller
  cannot see, applied uniformly to stored-project routes and to
  stateless payload endpoints that reference stored projects;
  ownership/membership fields cannot be rewritten via upsert or
  spoofed via payloads.
- **Abuse controls:** rate limiting on auth and analyze scopes
  (Redis fixed-window when available, in-process token bucket
  otherwise); input size limits; CORS allowlist from `CORS_ORIGINS`
  with credentials off; security headers on every response
  (`nosniff`, frame denial, no-referrer, restrictive CSP and
  Permissions-Policy, `no-store` on auth routes).
- **Upload hardening:** extension allow-list plus magic-byte
  signature checks (renamed binaries rejected), 5 MB cap enforced
  while reading, DOCX zip-bomb guards (entry count and uncompressed
  size) and XXE (DOCTYPE/ENTITY) rejection, encrypted-PDF rejection,
  binary-content detection in text files; uploaded content is parsed
  for text only, never executed or rendered.
- **Prompt-injection safeguards:** instruction-hierarchy guard note
  on every LLM call; untrusted client/project text delimited as
  data-only with delimiter escapes neutralised; injection-pattern
  detection flagged in metadata; structured-output schemas; evidence
  validation blanking/rejecting fabricated quotes and IDs; agents
  cannot approve scope regardless of input. Tested:
  `test_prompt_injection_input_does_not_break_analysis`,
  `test_prompt_injection_does_not_fabricate_or_approve`.
- **Output safety:** all user/model text escaped before rendering in
  the UI and in ReportLab PDFs; XSS payloads are stored and returned
  as JSON only (`test_xss_payload_stored_and_returned_as_json_only`).
- **Secrets:** API keys and connection strings only from environment
  variables, never logged, returned, or committed; a test scans
  tracked source for secrets (`test_no_secrets_in_tracked_source`);
  health/status endpoints return booleans and labels only.
- **Privacy gate:** synthetic data only to Gemini until billing/
  privacy approval is recorded (DEC-OPEN-03, ADR-0006); gateway
  logging excludes prompt/response bodies and redacts PII-like
  strings from error reasons.

Residual risks are stated in §27 (unsigned ledger, guest-pool
visibility, dev JWT fallback, CORS default, localStorage tokens).

## 23. Testing Strategy

The strategy is backend-contract-first: exercise the real FastAPI
application through `TestClient` with **no external services** —
`GEMINI_API_KEY`, `MONGODB_URI` and `REDIS_URL` unset — so the
deterministic fallbacks, in-memory store and guest flows are what
actually run, and mock Gemini at its two seams
(`backend.gemini_client.call_json` for the gateway/RIE path,
`backend.intelligence.llm_structured` for proposal/boardroom/change/
quality) to verify the AI paths' validation and labelling without a
live key. Synthetic fixture text only, consistent with ADR-0006.

Coverage by intent:

- **Core API** (`tests/test_api.py`): health, fallback and
  mocked-Gemini analysis (including fabricated-evidence blanking),
  short-request rejection, ledger verify + tamper detection, PDF
  bytes and 17 sections, WebSocket progress/result and error paths,
  project upsert/delete, category presence, grounded Q&A citations,
  scope-creep, what-if/risk.
- **Platform** (`tests/test_platform.py`): auth lifecycle, refresh
  rotation/reuse, Argon2id hashing, RBAC/BOLA/invitations, guest
  scoping, ingestion (chunks/offsets/dedupe, PDF/DOCX, bad
  signatures/oversize), contradictory/suggested categories, review
  version history + ledger, discovery flow/conditionals/provenance/
  dedupe/literacy and mocked Gemini adaptation, gateway retry/
  metadata/injection delimiters, schema validation, circuit breaker,
  evidence blanking, mocked Q&A labelling, prompt-injection
  resilience, rate limiting, security headers/correlation/error
  shape, in-process jobs fallback, sibling-router wiring.
- **Intelligence systems** (`tests/test_intelligence_systems.py`):
  proposal 24 sections/TBD honesty/pending approval, version history
  and edit persistence, section regeneration, boardroom seven
  agents/verdict bounds/timeline/evidence validity, boardroom
  WebSocket streaming, change impact transitive closure and
  estimates, compare/drift, quality traceability coverage math,
  report PDF bytes, and mocked-Gemini validation for proposal,
  boardroom (including supervisor guardrail and fabricated-agent
  fallback), change and quality, plus LLM routing order.
- **Security** (`tests/test_security.py`): auth failures, CSRF
  posture, viewer read-only, cross-user BOLA on project and sibling
  endpoints, upload signature/oversize/zip-bomb, prompt injection,
  XSS-as-JSON, rate-limit triggering, secret scan of tracked source,
  WebSocket auth behaviour.
- **Canonical end-to-end** (`tests/test_e2e_canonical.py`): a
  synthetic e-commerce scenario through the whole wired product —
  register → analyze → save → ingest txt+pdf → discovery → proposal
  (24 sections) → boardroom (7 agents + verdict) → change impact →
  quality traceability → requirement review → ledger verify →
  proposal + boardroom PDF bytes — plus a guest-mode core flow.

Not covered, honestly: frontend unit/component tests, browser
end-to-end tests, accessibility, visual regression, load/soak,
agent-quality evaluation against a labelled set, and any live
Gemini/MongoDB/Redis/ARQ behaviour.

## 24. Testing Results

Verified at reconciliation time by running the suite in this tree:

```
$ pytest tests/ -q
64 passed
```

| Test file | Tests | Result |
|---|---|---|
| `tests/test_api.py` | 15 | Passed |
| `tests/test_platform.py` | 23 | Passed |
| `tests/test_intelligence_systems.py` | 14 | Passed |
| `tests/test_security.py` | 10 | Passed |
| `tests/test_e2e_canonical.py` | 2 | Passed |
| **Total** | **64** | **64 passed, 0 failed** |

Conditions of the run: no `GEMINI_API_KEY`, `MONGODB_URI` or
`REDIS_URL` configured; Gemini paths exercised through mocks at
`backend.gemini_client.call_json` /
`backend.intelligence.llm_structured`; storage exercised on the
in-memory fallbacks. These results therefore verify the
deterministic engines, API contracts, auth/RBAC/BOLA, ingestion
hardening, discovery/proposal/boardroom/change/quality logic,
ledger integrity, PDF generation and security controls — and the
*validation/labelling* behaviour of the Gemini paths. They do **not**
verify live Gemini responses, live MongoDB/Redis/ARQ operation,
frontend rendering, or performance under load, and no such results
are claimed. No coverage percentage is reported, as none was
measured in this tree.

## 25. Deployment Architecture

The deployment unit is one repository deployed to **Vercel**
(`vercel.json`): the React + Vite frontend builds to static assets
(`npm run build` → `dist/`), and the FastAPI backend runs as a Python
Vercel Function via `api/index.py` (`maxDuration: 60`), with rewrites
sending `/api/(.*)` to the function and everything else to the SPA.
Secrets and integration settings are environment variables set in
the hosting dashboard (`.env.example` documents them): `GEMINI_API_KEY`
(+ optional `GEMINI_MODEL`), `MONGODB_URI`, `REDIS_URL`, `JWT_SECRET`,
`CORS_ORIGINS`, token TTLs, rate limits, and LLMGateway tuning/pricing.
`GET /api/health` reports configured/connected status as booleans for
post-deploy verification.

Known deployment constraints (ADR-0005): serverless execution caps
duration (long Gemini analyses can approach the 60 s function limit;
the frontend times out earlier and falls back), in-memory state is
per-instance and ephemeral (durable storage requires MongoDB),
long-lived WebSockets depend on the runtime (the frontend falls back
to HTTP, then to its local engine), and ARQ background workers cannot
run serverless — they require a long-lived backend host, as do
guaranteed realtime streaming and cross-instance progress delivery
via Redis pub/sub. Local development mirrors production shape:
Uvicorn serves the backend on port 8000 and the Vite dev server
proxies `/api` (including WebSockets) to it.

**Verification status:** the configuration, entrypoint and a
frontend build output (`dist/`) are present in the tree. A live
deployment, its environment variables, and any permanent live link
are **not verified from this repository**, and no deployment result
is claimed.

## 26. Screenshots

**No screenshots exist in this repository, and none are presented
here.** A search of the tree finds no screenshot or raster image
files (no `.png`/`.jpg`/`.webp`); the only imagery is three SVG
artwork files under `assets/` (`banner.svg`, `preview.svg`,
`architecture.svg`), which are illustrations used in the README —
`preview.svg` is artwork in the style of the interface, not a
capture of the running application, and must not be presented as
one. Browser visual QA — real screenshots, responsive-layout
verification and accessibility checking (gate BB-P2-007) — remains
outstanding (§27). Any future screenshot set should be captured from
the running application with synthetic data only (ADR-0006) and
added with the capture conditions stated.

## 27. Limitations

Stated plainly, in gate order:

1. **Live Gemini unverified; DEC-OPEN-03 pending.** Every Gemini
   path (RIE, discovery, proposal, boardroom, change, quality, Q&A,
   debate) is mock-tested only. Until Gemini billing and
   data-processing/privacy approval are recorded, only synthetic
   text may be sent to Gemini (ADR-0006). Model quality, latency and
   cost on real inputs are unmeasured; cost metadata is `null`
   unless price env vars are set.
2. **Live MongoDB/Redis/ARQ unverified (BB-P2-006).** Persistence,
   caching, pub/sub, Redis rate limiting and ARQ jobs are implemented
   with tested in-process fallbacks, but no live instance run is
   verified. Without MongoDB, state is per-instance and ephemeral;
   without Redis, caching/pub-sub are skipped; ARQ workers need a
   long-lived host.
3. **TypeScript deferred (ADR-0004).** The frontend is JSX/
   JavaScript; API contracts are enforced server-side by Pydantic
   and by convention client-side.
4. **Visual QA outstanding (BB-P2-007).** No screenshots, responsive
   verification matrix, or accessibility audit exists (§26). There
   are also no frontend tests, browser e2e tests, load tests, or a
   labelled agent-evaluation set; extraction quality (precision/
   recall per category) is unmeasured.
5. **Deployment unverified.** Vercel config and build output exist;
   live deployment, env vars and a permanent link are not verified
   from this tree. Serverless limits (duration, WebSockets, workers)
   apply until a backend host is provisioned (ADR-0005). No CI
   pipeline or lint/format configuration exists.
6. **Known code-level limitations:** analysis input silently
   truncated at 8,000 chars; Redis cache key carries no model/engine
   version (stale-engine results possible within the 1 h TTL) and
   cache-hit WebSocket progress is replayed presentationally;
   `PUT /api/projects/{id}` stores arbitrary JSON (ACL fields
   protected, no size/schema validation); frontend engine mirrors
   can drift from the backend (no parity tests); the ledger is
   unsigned (tamper-evident, not tamper-proof); answering a
   clarification auto-approves the linked requirement in the UI;
   boardroom sessions without a persisted project do not survive
   restart; quality/change results are not persisted; no MongoDB
   indexes are created; refresh-token records are never purged;
   guest-pool projects are visible to headerless guests; auth tokens
   live in `localStorage`; CORS defaults to `*`; without
   `JWT_SECRET` an insecure dev fallback signs tokens (reported by
   `/api/health`).
7. **Product absences:** no email sending, password reset, account
   deletion, OCR, idempotency keys, pagination, or optimistic
   concurrency.

## 28. Future Enhancements

In dependency order, each gated on the verification it needs:

1. **Close the live-verification gates:** record DEC-OPEN-03
   (Gemini billing/privacy) and verify live Gemini end-to-end with
   synthetic data, then with approved real data; provision MongoDB
   Atlas and managed Redis, verify live persistence/cache/pub-sub/
   rate limiting and an ARQ worker on a long-lived backend host
   (BB-P2-006, ADR-0005); run browser visual QA with screenshots,
   responsive and accessibility checks (BB-P2-007).
2. **Evaluation and quality measurement:** a labelled request set
   for per-category precision/recall and evidence accuracy; frontend
   component tests and browser e2e; load/soak testing of analysis
   and boardroom paths; CI (tests, build, lint) on every push.
3. **TypeScript migration** (ADR-0004) with shared API types
   generated from the Pydantic/OpenAPI contract, retiring frontend/
   backend engine drift via parity tests or a single shared engine.
4. **Data-layer hardening:** MongoDB indexes (owner/createdAt,
   members, email unique, source sha256+scope), cache-key versioning
   (engine/model/prompt), refresh-token purging, backup/restore
   drills, signed ledger entries.
5. **Account completeness:** email verification, password reset,
   invitation emails, account/data deletion, and organisation-level
   tenancy if multi-team use requires it.
6. **Product depth:** OCR for scanned PDFs; persisted quality/change
   artefacts and baseline snapshots; boardroom session collection
   with staleness detection against the ledger head; discovery over
   ingested documents with page/offset evidence anchors; richer
   dependency visualisation; proposal export formats beyond PDF/
   Markdown.
7. **Operations:** structured metrics/tracing and alerting on the
   gateway and API, cost budgets per workspace once pricing is
   configured, and idempotency keys + pagination + optimistic
   concurrency for multi-client API use.

## 29. Conclusion

BriefBuddy delivers the complete pre-development workflow it set out
to build: six intelligence systems over one evidence model, wired
through 39 API endpoints and an 11-view frontend, with human
approval authority preserved throughout and a hash-chained record of
every decision. The deterministic floor means the product works with
no external services; the LLMGateway means Gemini, when configured
and approved, enriches every system under identical validation and
labelling rules. The 64-test suite verifies the contracts, security
controls and deterministic logic, and the canonical end-to-end test
walks the full journey from registration to report PDFs.

What remains is verification, not construction: live Gemini under a
recorded billing/privacy decision, live MongoDB/Redis/ARQ on
provisioned infrastructure, visual QA with real screenshots, and
the TypeScript migration. Those gates are named, owned and stated
honestly in [MASTER_STATUS.md](MASTER_STATUS.md) — which is itself
the product's core claim applied to its own development: evidence
first, unknowns labelled, nothing claimed before it is true.

## 30. References

**Project documents**

- [MASTER_STATUS.md](MASTER_STATUS.md) — phase status with
  file/route/test evidence, gates, known inconsistencies.
- [API.md](API.md) — all 39 endpoint and WebSocket contracts.
- [DATABASE.md](DATABASE.md) — 5 collections, embedded artefacts,
  Redis, localStorage, provenance.
- [ARCHITECTURE.md](ARCHITECTURE.md), [AGENTS.md](AGENTS.md),
  [PRODUCT.md](PRODUCT.md), [SECURITY.md](SECURITY.md),
  [TESTING.md](TESTING.md), [DEPLOYMENT.md](DEPLOYMENT.md),
  [USER_GUIDE.md](USER_GUIDE.md), [PRESENTATION.md](PRESENTATION.md).
- Architecture decision records: [ADR-0001](adr/ADR-0001-modular-monolith.md)
  modular monolith; [ADR-0002](adr/ADR-0002-deterministic-fallback-labelling.md)
  deterministic fallback labelling; [ADR-0003](adr/ADR-0003-guest-mode-optional-auth.md)
  guest mode + optional RBAC; [ADR-0004](adr/ADR-0004-typescript-deferred.md)
  TypeScript deferred; [ADR-0005](adr/ADR-0005-vercel-serverless-backend-host.md)
  Vercel serverless host; [ADR-0006](adr/ADR-0006-synthetic-data-only-gemini.md)
  synthetic data only until Gemini approval.

**Code evidence cited**

- Backend: `backend/main.py`, `agents.py`, `boardroom.py`,
  `discovery.py`, `proposal.py`, `change.py`, `quality.py`,
  `ingestion.py`, `intelligence.py`, `fallback_engine.py`,
  `llm_gateway.py`, `gemini_client.py`, `auth.py`, `access.py`,
  `store.py`, `jobs.py`, `ledger.py`, `pdf.py`, `models.py`.
- Frontend: `src/App.jsx`, `src/components/*.jsx`, `src/lib/*.js`.
- Tests: `tests/test_api.py` (15), `tests/test_platform.py` (23),
  `tests/test_intelligence_systems.py` (14),
  `tests/test_security.py` (10), `tests/test_e2e_canonical.py` (2) —
  64 total, passing at reconciliation.

**External documentation** (technologies as used; no external
results or benchmarks are relied upon in this report)

- React — https://react.dev/ · Vite — https://vite.dev/ ·
  Tailwind CSS — https://tailwindcss.com/ ·
  shadcn/ui — https://ui.shadcn.com/
- FastAPI — https://fastapi.tiangolo.com/ ·
  Pydantic — https://docs.pydantic.dev/ ·
  LangGraph — https://www.langchain.com/langgraph
- Google Gemini API — https://ai.google.dev/ ·
  MongoDB — https://www.mongodb.com/ ·
  Redis — https://redis.io/ · ARQ — https://arq-docs.helpmanual.io/
- ReportLab — https://www.reportlab.com/ ·
  Vercel — https://vercel.com/
