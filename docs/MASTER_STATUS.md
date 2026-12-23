# BriefBuddy — Master Status

> **Last reconciled:** 2026-12-23, against the actual code in this tree
> (route decorators and the FastAPI OpenAPI document, `backend/store.py`
> collections, `src/App.jsx` + `src/components/`, and `tests/*.py`).
> **Verification run for this reconciliation:** `pytest tests/ -q` →
> **64 passed** (no `GEMINI_API_KEY` / `MONGODB_URI` / `REDIS_URL` set;
> Gemini paths are mock-tested, never live-verified — see gates below).
> **Wired API surface:** **40 endpoints** under `/api` — 38 HTTP routes
> (visible in the OpenAPI document) + 2 WebSockets
> (`WS /api/ws/analyze`, `WS /api/ws/boardroom`). FastAPI's built-in
> `/docs`, `/redoc`, `/openapi.json` routes are not counted.
> **Persistence:** 5 MongoDB collections in database `briefbuddy`
> (`projects`, `users`, `refresh_tokens`, `sources`,
> `discovery_sessions`), each with an in-process-memory fallback;
> proposal/boardroom artefacts are embedded in the project document.
>
> This document describes what exists. Anything not verified live is
> labelled **Partial** or **Blocked**, never upgraded by assumption.

## Status legend

| Status | Meaning |
|---|---|
| **Implemented** | Code present, wired into the running app, and covered by a test or a directly readable route/function. |
| **Partial** | Code present and wired, but with a known gap or an unverified live path. |
| **Blocked** | Cannot be completed/verified until an external gate clears (see §Outstanding gates). |
| **Missing** | Not present in the tree. |
| **Deferred** | Deliberately postponed by a recorded decision (ADR). |

## What exists today (verified)

- **Frontend:** React 18.3 + Vite 6 + Tailwind CSS 3.4 + shadcn/ui
  (Radix Slot/Tabs) + Lucide icons, plain JSX/JavaScript
  (`package.json`, `components.json` `"tsx": false`). App shell with
  11 views (`src/components/AppShell.jsx` `NAV_ITEMS`: Dashboard,
  Projects, Analysis, Discovery, Proposal, Boardroom, Change, Quality,
  Ledger, Reports, Settings) plus an Auth view; analysis workspace in
  `src/App.jsx` (1,832 lines); panels in `src/components/*.jsx`;
  client logic in `src/lib/{api,auth,http,exports,fallbackEngine,
  intelligence,ledger,source,utils}.js`.
- **Backend:** Python 3.12 (`.python-version`), FastAPI modular
  monolith (`backend/main.py`, 956 lines) with five sibling routers
  (`proposal`, `boardroom`, `change`, `quality`, `pdf` — each
  `APIRouter(prefix="/api")`, included at the end of `main.py`),
  LangGraph graphs in `backend/agents.py` (RIE) and
  `backend/boardroom.py` (BRM), centralised `backend/llm_gateway.py`
  in front of `backend/gemini_client.py`, Pydantic v2 contracts in
  `backend/models.py`. Vercel entrypoint `api/index.py`.
- **Tests:** 64 pytest tests — `tests/test_api.py` (15),
  `tests/test_platform.py` (23), `tests/test_intelligence_systems.py`
  (14), `tests/test_security.py` (10), `tests/test_e2e_canonical.py`
  (2). All backend/API level (FastAPI `TestClient`); no frontend,
  browser-e2e, accessibility, load, or live-service tests.
- **Persistence:** MongoDB when `MONGODB_URI` is set (5 collections,
  see [DATABASE.md](DATABASE.md)), otherwise in-process memory;
  Redis analysis cache + progress pub/sub + rate limiting when
  `REDIS_URL` is set, otherwise skipped/in-process; browser
  `localStorage` mirror (`briefbuddy.projects.v1`, guest id
  `briefbuddy.guestId.v1`, auth tokens `briefbuddy.auth.v1`).
- **Auth:** optional accounts (Argon2id + JWT access/refresh with
  rotation and reuse detection) with guest mode as the default;
  per-project RBAC (`owner`/`editor`/`viewer`) and BOLA protection
  (`backend/auth.py`, `backend/access.py`).

---

## Phase 0 — Foundations, RIE core & decision intelligence

| # | Task | Status | Evidence |
|---|---|---|---|
| 0.1 | React+Vite+Tailwind+shadcn/ui JSX frontend scaffold | Implemented | `package.json`, `vite.config.js`, `tailwind.config.js`, `components.json`, `src/components/ui/{badge,button,card,input,tabs,textarea}.jsx` |
| 0.2 | FastAPI backend package + Vercel Python entrypoint | Implemented | `backend/main.py`, `api/index.py`, `vercel.json` (`api/index.py` `maxDuration: 60`, `/api/(.*)` rewrite, SPA fallback) |
| 0.3 | Pydantic v2 API contract models | Implemented | `backend/models.py` (`AnalyzeRequest`, `Requirement`, `Question`, `Counts`, `AnalysisResult`, `Project`, auth/discovery/review requests, …) |
| 0.4 | Environment-variable template, no committed secrets | Implemented | `.env.example` (Gemini, MongoDB, Redis, JWT, CORS, rate-limit and LLMGateway tuning variables) |
| 0.5 | Documentation set (`docs/**`) + ADRs | Implemented | `docs/{MASTER_STATUS,PRODUCT,ARCHITECTURE,AGENTS,API,DATABASE,SECURITY,TESTING,DEPLOYMENT,USER_GUIDE,DEMO_SCRIPT,PRESENTATION,FINAL_REPORT}.md`, `docs/adr/` (ADR-0001…0006) |
| 0.6 | TypeScript migration (frontend + shared types) | Deferred | ADR-0004. JSX today; `components.json` `"tsx": false`; no `tsconfig` |
| 0.7 | CI pipeline (lint, typecheck, tests, build on push) | Missing | No `.github/workflows/` or equivalent in tree |
| 0.8 | Lint/format configuration (ESLint/Prettier, Ruff/Black) | Missing | No config files in tree; no lint scripts in `package.json` |
| 0.9 | LangGraph six-node RIE graph: supervisor → requirements → ambiguity → missing_info → tech_advisor → evidence_auditor | Implemented | `backend/agents.py:build_graph()`, `NODE_MESSAGES`; `POST /api/analyze`, `WS /api/ws/analyze` |
| 0.10 | Seven requirement categories (confirmed, unclear, missing, assumed, out_of_scope, contradictory, suggested) with caps | Implemented | `agents.py:CAPS` (12/12/13/8/8/8/6), `MAX_QUESTIONS=40`, `MAX_TECH=10`; `models.py:RequirementType`, `Counts`; `test_assumed_and_out_of_scope_categories`, `test_contradictory_and_suggested_categories` |
| 0.11 | Evidence Auditor: verbatim-quote verification, dedupe, ID reassignment (`c/u/m/a/o/x/s` + `q`), question relinking, honest `source`/`source_type` labelling | Implemented | `agents.py:evidence_auditor_node`; `test_analyze_fallback_without_gemini_key`, `test_analyze_with_mocked_gemini` (fabricated quote blanked). ADR-0002 |
| 0.12 | Deterministic fallback engine (per-agent slices, mix-and-match) + frontend mirror | Implemented (drift risk, see inconsistencies) | `backend/fallback_engine.py`, `backend/intelligence.py` (`assumed_slice`, `out_of_scope_slice`); `src/lib/fallbackEngine.js`, `src/lib/intelligence.js` |
| 0.13 | Centralised LLMGateway: retry/backoff, circuit breaker, injection delimiters, structured-output + evidence validation, token/cost metadata | Implemented (mock-tested) | `backend/llm_gateway.py:LLMGateway.generate_structured`, `gateway` singleton; `test_gateway_retry_metadata_and_injection_delimiters`, `test_gateway_schema_validation_and_circuit_breaker`, `test_gateway_evidence_validation_blanks_fabricated`, `test_llm_routing_gateway_then_gemini_client_then_deterministic` |
| 0.14 | Gemini structured-JSON client with model fallback | Partial | `backend/gemini_client.py`: `GEMINI_MODEL` default `gemini-2.5-flash`, fallback `gemini-2.0-flash` on 404/400, 60 s timeout, temperature 0.3. **Live Gemini is mock-tested only; DEC-OPEN-03 pending** (gate 2) |
| 0.15b | AI chatbot: floating project-aware assistant (requirements/proposal/boardroom/risks grounding, evidence citations, suggested actions), Gemini via LLMGateway + labelled deterministic fallback, BOLA-guarded, history bounded to 12 turns | Implemented | `backend/chat.py`, `POST /api/chat`, `src/components/ChatWidget.jsx`; `tests/test_chat.py` (9 tests) |
| 0.15 | Decision tools: Debate Arena, dependency/provenance graph, Risk & Readiness, What-If (8 toggles), Scope Creep Radar, grounded Q&A with citations | Implemented | `backend/intelligence.py` (`build_debate`, `build_dependencies`, `risk_assessment`, `what_if`, `scope_creep`, `answer_question`); `POST /api/qa`, `/api/scope-creep`, `/api/what-if`, `/api/risk`; `test_qa_grounded_with_citations`, `test_scope_creep_radar`, `test_what_if_and_risk_endpoints` |
| 0.16 | 17-section project brief (deterministic assembly, honest `TBD`) + copy/Markdown + ReportLab PDF | Implemented | `intelligence.py:brief_sections`, `BRIEF_SECTION_TITLES` (17); `backend/pdf.py:generate_brief_pdf`, `POST /api/brief/pdf`; `test_brief_has_17_sections`, `test_pdf_contains_17_sections`, `test_pdf_endpoint_returns_pdf_bytes` |
| 0.17 | SHA-256 hash-chained decision ledger + verify endpoint + frontend mirror | Implemented | `backend/ledger.py`, `POST /api/ledger/verify`, `src/lib/ledger.js`, `src/components/LedgerPanel.jsx`; `test_ledger_verify_valid_and_tamper_detected` |
| 0.18 | Human review: six review statuses (`Pending/Accepted/Rejected/Modified/Deferred/Approved`), per-requirement version history, ledger entry per review | Implemented | `POST /api/projects/{id}/requirements/{req_id}/review` (`main.py:review_requirement`), `fallback_engine.REVIEW_STATUSES`/`normalize_requirement`; `test_review_status_version_history_and_ledger` |
| 0.19 | Project CRUD + WebSocket agent-progress streaming with HTTP + local-engine fallbacks | Implemented | `GET/POST` analyze, `GET /api/projects`, `GET/PUT/DELETE /api/projects/{id}`, `WS /api/ws/analyze`; `src/lib/api.js:analyzeRequest`; `test_project_upsert_and_delete`, `test_websocket_progress_then_result`, `test_websocket_short_request_errors` |
| 0.20 | MongoDB persistence with in-memory fallback; Redis cache/pub-sub | Partial | `backend/store.py` (dual-write, merge-on-list). **Live MongoDB/Redis unverified** (gate 1); no application indexes are created |
| 0.21 | Background jobs (ARQ on Redis) with labelled in-process fallback | Partial | `backend/jobs.py:enqueue_analysis`, `WorkerSettings` (`arq>=0.26` in `requirements.txt`); `test_jobs_in_process_fallback`. **Live ARQ worker unverified** (gate 1); HTTP API does not depend on it |

## Phase 1 — Identity, access & platform hardening

| # | Task | Status | Evidence |
|---|---|---|---|
| 1.1 | Accounts: register/login/refresh/logout/me; Argon2id hashing (labelled scrypt fallback if library absent); JWT HS256 access (default 900 s) + rotating refresh (default 7 days) with family reuse detection | Implemented | `backend/auth.py` (`register`, `login`, `refresh`, `logout`, `hash_password`); `POST /api/auth/{register,login,refresh,logout}`, `GET /api/auth/me`; `test_auth_register_login_me_logout`, `test_refresh_rotation_and_reuse_revokes_family`, `test_passwords_are_argon2id_hashed`, `test_auth_failures` |
| 1.2 | Guest mode (default, `X-Guest-Id` scoping) + invalid-token-is-401 rule | Implemented | `auth.py:resolve_principal`, `project_role`; ADR-0003; `test_guest_mode_and_guest_scoping`, `test_guest_mode_core_flow`, `test_websocket_auth_behaviour` |
| 1.3 | RBAC (`owner`/`editor`/`viewer`), invitations (activate on register/login; no email sent), BOLA protection (404, not 403, for invisible projects; viewers read-only; owner-only delete/members) | Implemented | `auth.py:invite_member`, `require_project`; `backend/access.py:guard_project`/`guard_payloads` for sibling routers; `POST/GET /api/projects/{id}/members`; `test_rbac_bola_and_invitations`, `test_rbac_viewer_is_read_only`, `test_bola_cross_user_project_and_sibling_endpoints` |
| 1.4 | Rate limiting (auth + analyze scopes; Redis fixed-window when available, in-process token bucket otherwise; 429 + `Retry-After`) | Implemented (live Redis path unverified) | `auth.py:check_rate_limit`; `test_rate_limit_on_auth`, `test_rate_limiting_triggers` |
| 1.5 | CORS allowlist from env, security headers, correlation IDs, standard error shape `{error, code, correlation_id[, details]}` | Implemented | `main.py` middleware + exception handlers; `CORS_ORIGINS` (default `*`, credentials off, Bearer-only auth); `test_security_headers_correlation_and_error_shape`, `test_csrf_posture_bearer_only_no_cookies` |
| 1.6 | Frontend auth + shell/panels, source labelling (Gemini vs deterministic) on every AI output | Implemented | `src/components/{AppShell,AuthPanel,Dashboard,SettingsPanel,shared}.jsx`, `src/lib/{auth,http,source}.js` |

## Phase 2 — Document ingestion

| # | Task | Status | Evidence |
|---|---|---|---|
| 2.1 | Server-side `.txt`/`.md`/`.pdf`/`.docx` ingestion: 5 MB cap, extension allow-list + magic-byte checks, DOCX zip-bomb/XXE guards, encrypted-PDF rejection, exact-offset chunks (1,000 chars) | Implemented | `backend/ingestion.py:parse_upload`, `chunk_text`; `POST /api/ingest` (multipart, optional `project_id`); `test_ingest_txt_chunks_offsets_and_duplicate`, `test_ingest_pdf_and_docx`, `test_ingest_rejects_bad_signature_oversize_and_type`, `test_upload_bad_signature_oversize_and_zip_bomb` |
| 2.2 | Immutable SHA-256-addressed source records, per-scope dedupe (`duplicate: true`), project `source_ids` + ledger entry | Implemented | `ingestion.py:ingest_upload` → `sources` collection via `store.save_doc`; `main.py:ingest` |
| 2.3 | OCR for scanned/image PDFs | Missing (honest warning returned) | `ingestion.py:_parse_pdf` warning text; no OCR dependency |

## Phase 3 — Interactive Discovery

| # | Task | Status | Evidence |
|---|---|---|---|
| 3.1 | Domain decision trees (ecommerce, booking, saas, mobile, portfolio, enterprise, other) with conditional follow-ups, priorities, plain/technical phrasing (literacy adaptation) | Implemented | `backend/discovery.py:TREES`, `canonical_domain`, `_present_question`; `test_discovery_session_flow_conditionals_and_provenance`, `test_discovery_literacy_adaptation` |
| 3.2 | Knowledge-gap extraction from analysis (priority by category; dedupe; suppression of answered/decided items) | Implemented | `discovery.py:knowledge_gaps`; `test_discovery_gap_dedupe_and_suppression` |
| 3.3 | Session lifecycle + answer provenance (who/when/source, ambiguity flag) + ledger event per answer; sessions persisted | Implemented | `POST /api/discovery/sessions`, `GET /api/discovery/sessions/{id}`, `POST /api/discovery/sessions/{id}/answer`; `discovery_sessions` collection; `src/components/DiscoveryPanel.jsx` |
| 3.4 | Gemini-generated/adapted questions via LLMGateway (capped, deduped), deterministic queue on any failure | Implemented (mock-tested) | `discovery.py:_gemini_questions`, `MAX_GEMINI_QUESTIONS=8`; `test_discovery_gemini_questions_and_adaptation_mocked` |

## Phase 4 — Proposal generation

| # | Task | Status | Evidence |
|---|---|---|---|
| 4.1 | 24-section proposal, deterministic from analysis data, unknowns `Pending/TBD`, per-section `source` label | Implemented | `backend/proposal.py:SECTION_TITLES` (24), `build_sections_deterministic`; `POST /api/proposal/generate`; `test_proposal_24_sections_tbd_honesty_and_pending_approval` |
| 4.2 | Gemini section enrichment with evidence validation (fabricated-evidence sections rejected); human-approval section never LLM-written | Implemented (mock-tested) | `proposal.py:_gemini_sections`; `test_gemini_proposal_sections_labelled_and_fabricated_evidence_rejected` |
| 4.3 | Section regenerate, human edits as new versions, version history, explicit human approval only (`{status, approved_by}`), persistence into project document | Implemented | `POST /api/proposal/section/regenerate`, `PUT /api/proposal`, `GET /api/proposal/{project_id}`; `test_proposal_version_history_and_edit_persistence`, `test_proposal_section_regenerate_and_unknown_section`; `src/components/ProposalPanel.jsx` |

## Phase 5 — Virtual Boardroom (BRM)

| # | Task | Status | Evidence |
|---|---|---|---|
| 5.1 | Seven stakeholder agents (Project Manager, Technical Architect, Business/Financial Analyst, Security/Privacy, QA, UX/End-User, Client Representative) + Supervisor; bounded LangGraph: review → challenge/response (1 round) → re-evaluation → supervisor consolidation | Implemented | `backend/boardroom.py:AGENTS`, `build_boardroom_graph()`; `POST /api/boardroom/sessions`, `GET /api/boardroom/sessions/{id}`, `WS /api/ws/boardroom`; `test_boardroom_seven_agents_verdict_bounded_timeline_valid_evidence`, `test_boardroom_websocket_streams_progress_then_final` |
| 5.2 | Advisory-only verdicts (`Approved` / `Approved with conditions` / `Needs revision` / `Not ready`), guardrail: Gemini cannot return plain `Approved` over open gaps; human approval stays `Pending` | Implemented (mock-tested for Gemini path) | `boardroom.py:VERDICTS`, `DISCLAIMER`, `_supervisor_node`, `_deterministic_verdict`; `test_gemini_boardroom_agents_and_supervisor_guardrail`, `test_gemini_boardroom_fabricated_agent_falls_back` |
| 5.3 | Boardroom UI panel with per-agent source badges; sessions embedded in project (`boardroom`, `boardroom_sessions`) + in-process session cache | Implemented | `src/components/BoardroomPanel.jsx`; `boardroom.py:_persist` |

## Phase 6 — Change Intelligence

| # | Task | Status | Evidence |
|---|---|---|---|
| 6.1 | Impact analysis: seed resolution, direct + indirect (transitive closure) affected requirements over dependency edges, affected features/deliverables, labelled effort/timeline/scope/risk estimates (no invented currency) | Implemented | `backend/change.py:analyse_impact`, `impact_graph`, `CHANGE_TYPES`; `POST /api/change/impact`; `test_change_impact_transitive_closure_and_estimates` |
| 6.2 | Version compare (requirements/questions/proposal-sections/features/counts diff) and scope-drift timeline (ledger + proposal versions + boardroom runs) | Implemented | `change.py:compare_versions`, `scope_drift`; `POST /api/change/compare`, `POST/GET /api/change/drift`; `test_change_compare_and_drift` |
| 6.3 | Gemini impact narrative validated to computed affected IDs only; Change UI panel | Implemented (mock-tested) | `change.py:analyse_impact` Gemini branch; `test_gemini_change_and_quality_validated`; `src/components/ChangePanel.jsx` |

## Phase 7 — Quality Intelligence

| # | Task | Status | Evidence |
|---|---|---|---|
| 7.1 | Definition of Done, acceptance criteria, functional + negative test cases for confirmed/approved requirements; traceability matrix; deterministic coverage math; uncovered list with reasons | Implemented | `backend/quality.py:generate_quality`, `DEFINITION_OF_DONE`; `POST /api/quality/generate`; `test_quality_traceability_coverage_math` |
| 7.2 | Gemini criteria/test enrichment validated to eligible IDs (fabricated IDs rejected, deterministic gap-fill); every item `pending_review`/advisory | Implemented (mock-tested) | `quality.py:generate_quality` Gemini branch; `test_gemini_change_and_quality_validated`; `src/components/QualityPanel.jsx` |

## Phase 8 — Reports, accountability & canonical verification

| # | Task | Status | Evidence |
|---|---|---|---|
| 8.1 | ReportLab proposal report PDF (24 sections, boardroom findings, approval info, version/timestamp) and boardroom report PDF (verdict, 7 reviews, challenges, timeline); missing boardroom renders `Pending/TBD`, never a fabricated verdict | Implemented | `backend/pdf.py:generate_proposal_pdf`, `generate_boardroom_pdf`; `POST /api/reports/proposal/pdf`, `POST /api/reports/boardroom/pdf`; `test_proposal_pdf_bytes_and_brief_pdf_unchanged`; `src/components/ReportsPanel.jsx` |
| 8.2 | Accountability: ledger entries for analysis, debate, reviews, ingestion, discovery answers; proposal/boardroom approval state always human-owned; source labelling end-to-end | Implemented | `main.py:_build_project`, `review_requirement`, `ingest`, `answer_discovery_session`; `proposal.py`/`boardroom.py` approval fields; `src/lib/source.js` |
| 8.3 | Canonical end-to-end verification (synthetic e-commerce: register → analyze → ingest → discovery → proposal → boardroom → change → quality → review → ledger verify → PDFs) + guest core flow | Implemented | `tests/test_e2e_canonical.py` (2 tests), part of the 64 passing |
| 8.4 | Security test suite (auth failures, CSRF posture, RBAC/BOLA, upload abuse, prompt injection, XSS-as-JSON, rate limiting, secret scan, WebSocket auth) | Implemented | `tests/test_security.py` (10 tests); `test_prompt_injection_input_does_not_break_analysis`, `test_prompt_injection_does_not_fabricate_or_approve` |
| 8.5 | Sibling-router wiring verified in the real app | Implemented | `main.py` router inclusion loop; `test_sibling_routers_included_when_present`; OpenAPI lists 37 HTTP routes |

## Phase 9 — Deployment, final report & presentation

| # | Task | Status | Evidence |
|---|---|---|---|
| 9.1 | Vercel deployment config (static frontend + Python function) | Partial | `vercel.json`, `api/index.py`, `dist/` build output present. **Live deployment/env vars not verified from this tree** |
| 9.2 | Docs reconciliation + final report (this pass) | Implemented | `docs/MASTER_STATUS.md`, `docs/API.md`, `docs/DATABASE.md`, `README.md`, `docs/FINAL_REPORT.md` (30 sections) |
| 9.3 | Presentation material | Implemented | `docs/PRESENTATION.md` present in tree |
| 9.4 | Backend host for long-lived WebSockets/workers | Blocked | ADR-0005; not provisioned |
| 9.5 | MongoDB Atlas / managed Redis provisioning + backups + restore drill | Blocked | Code supports `MONGODB_URI`/`REDIS_URL`; no provisioned instance or drill verified |
| 9.6 | Visual QA (browser screenshots, responsive/accessibility verification) | Missing | No screenshot files in tree (only `assets/*.svg` artwork); no a11y tooling/tests. Outstanding |
| 9.7 | Frontend unit/component tests, browser e2e, agent evaluation set, load testing, observability (metrics/tracing) | Missing | No test runner in `package.json`; gateway logging exists (`llm_gateway.py` logger, PII-safe) but no metrics/tracing setup |

---

## Outstanding gates

These gates block claims of production readiness regardless of code status:

1. **Live MongoDB / Redis / ARQ verification (BB-P2-006).** Store,
   cache, pub/sub, rate-limit and ARQ code exists (`store.py`,
   `auth.py`, `jobs.py`) and the in-process fallbacks are tested, but
   no live MongoDB, Redis, or ARQ worker run is verified in this
   tree. Do not claim durable multi-instance storage, cross-instance
   progress delivery, or background-job execution until a live check
   passes.
2. **Gemini billing / privacy approval — DEC-OPEN-03 pending,
   synthetic data only.** Until billing and data-processing/privacy
   approval for real client text is recorded, only synthetic text may
   be sent to Gemini (ADR-0006). Every Gemini path (RIE, discovery,
   proposal, boardroom, change, quality, Q&A, debate) is
   **mock-tested only**; no verified live Gemini call exists in this
   tree.
3. **TypeScript migration deferred (ADR-0004).** Frontend remains
   JSX/JavaScript; contracts are enforced by Pydantic on the backend
   and by convention on the frontend.
4. **Visual QA outstanding (BB-P2-007).** No browser screenshots or
   responsive/accessibility verification evidence exists in the tree
   (`assets/preview.svg` is artwork, not a screenshot).
5. **Deployment blockers.** Environment variables (`GEMINI_API_KEY`,
   optionally `GEMINI_MODEL`, `MONGODB_URI`, `REDIS_URL`,
   `JWT_SECRET`, `CORS_ORIGINS`, rate-limit/LLM tuning) must be set by
   the project owner in the hosting dashboard; secrets never go in
   git or chat. Without `JWT_SECRET` an insecure dev fallback signs
   tokens and `/api/health` says so. A backend-host decision is
   required for durable WebSockets/workers (ADR-0005). No permanent
   live link is verified from this tree.

## Known inconsistencies & limitations (found at reconciliation)

1. `backend/models.py` module docstring still shows the old
   five-field analysis shape and `counts: {confirmed, unclear,
   missing}`; the models themselves carry all seven categories,
   `source_type`, `agent_sources` and `llm`. The code is correct; the
   docstring is stale.
2. Redis analysis-cache key is `briefbuddy:analysis:<sha256(request)>`
   with no model/engine/prompt version: a fallback-produced analysis
   can be served after Gemini is configured (and vice versa) for up
   to the 1 h TTL. On a cache hit, `WS /api/ws/analyze` replays all
   six progress events although no agent ran — presentational, not
   real execution.
3. `POST /api/analyze` silently truncates requests to 8,000 chars
   (`MAX_REQUEST_CHARS`); the UI does not warn. Evidence quotes are
   verified against the truncated text.
4. `PUT /api/projects/{id}` accepts an arbitrary JSON object (extra
   fields allowed; ownership/membership fields are protected from
   rewrite, but there is no size/schema validation beyond that) —
   stored projects are not guaranteed to match `Project`.
5. Frontend duplicates backend engines (`src/lib/fallbackEngine.js`,
   `intelligence.js`, `ledger.js`) with no parity tests; local-engine
   results can differ from backend results.
6. Ledger is tamper-*evident*, not tamper-*proof*: an unsigned hash
   chain can be recomputed wholesale by anyone with write access.
7. Answering a clarification question in the workspace auto-approves
   the linked requirement (`src/App.jsx`) — a product decision that
   should stay explicit in UX copy.
8. Boardroom sessions live in an in-process dict plus the embedded
   project copy; without MongoDB (or a project ID) a session does not
   survive restart or instance change. Quality/change results are
   computed statelessly and not persisted.
9. Guest-pool projects (no owner, no guest ID) remain accessible to
   headerless guests so the no-login flow works; treat shared
   deployments as public workspaces and use synthetic text there.
10. No application MongoDB indexes are created; `list_projects`
    sorts by `createdAt` (Mongo side capped at 200) without an index.

## How to update this file

Move a row to Implemented only with file/route/test evidence, note the
verification command run, and remove a gate only when the external
check has actually passed.
