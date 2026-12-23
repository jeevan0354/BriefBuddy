# BriefBuddy — API Contracts

> Reconciled 2026-12-23 against the wired code: route decorators in
> `backend/main.py` and the six sibling routers (`backend/proposal.py`,
> `backend/boardroom.py`, `backend/change.py`, `backend/quality.py`,
> `backend/pdf.py`, `backend/chat.py`, each `APIRouter(prefix="/api")`
> and included by `main.py`), cross-checked with the FastAPI OpenAPI
> document.
> **40 endpoints under `/api`: 38 HTTP + 2 WebSockets.** Every endpoint
> below exists and is reachable; there are no planned-but-absent routes
> in this document. FastAPI's built-in `GET /docs`, `GET /redoc`,
> `GET /openapi.json` also exist but are not part of the supported
> contract and are not counted.

## Conventions

- Base path: `/api`. JSON in/out unless noted (PDF downloads,
  multipart ingest).
- **Auth is optional.** No `Authorization` header = guest mode; the
  core flow works for guests, scoped by the `X-Guest-Id` header when
  provided. Accounts use `Authorization: Bearer <access_token>`
  (JWT HS256). A present-but-invalid/expired Bearer token is a `401`,
  never a silent guest. No cookies are used for auth, so classic CSRF
  does not apply (`test_csrf_posture_bearer_only_no_cookies`).
- **RBAC/BOLA:** authenticated users only access their own/member
  projects (roles `owner`/`editor`/`viewer`); viewers are read-only;
  only owners delete projects or manage members. Projects the caller
  cannot see return `404`, not `403`. Stateless payload endpoints
  (proposal/boardroom/change/quality/reports/Q&A/brief PDF) apply the
  same guard when the payload references a stored project
  (`backend/access.py:guard_project`); with no stored match they
  compute on caller-supplied data only.
- **Errors:** `{ "error": "<message>", "code": "<code>",
  "correlation_id": "<id>"[, "details": [...]] }` with an
  `X-Correlation-Id` response header. Validation failures are `422`
  (`code: "validation_error"`, per-field `details`). Unhandled errors
  are `500` (`code: "internal_error"`, no internals leaked). Rate
  limiting returns `429` (`code: "rate_limited"`, `Retry-After: 60`).
- **Security headers** on every HTTP response:
  `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`,
  `Content-Security-Policy: default-src 'none'`,
  `Permissions-Policy: camera=(), microphone=(), geolocation=()`;
  `/api/auth/*` also gets `Cache-Control: no-store`. CORS origins come
  from `CORS_ORIGINS` (comma-separated, default `*`),
  `allow_credentials=False`.
- **Rate limits:** auth and analyze scopes, default 60/min per client
  identity (`RATE_LIMIT_AUTH_PER_MINUTE`,
  `RATE_LIMIT_ANALYZE_PER_MINUTE`); Redis fixed-window when
  `REDIS_URL` is reachable, in-process token bucket otherwise.
- **Limits:** analysis request text is stripped and truncated to
  8,000 chars, minimum 20. Q&A question truncated to 1,000 chars;
  scope-creep message to 8,000 (minimum 10); discovery answer max
  2,000 chars; upload max 5 MB.
- **Idempotency:** no endpoint accepts idempotency keys.
  `POST /api/analyze` creates a new project on every call (even on a
  Redis cache hit for the analysis). `PUT /api/projects/{id}` and
  `PUT /api/proposal` are full-object upserts (last write wins, no
  version check). Ingestion dedupes identical bytes per owner scope
  by SHA-256.
- **Timestamps:** ISO-8601 UTC with `Z`. **IDs:** server project IDs
  are 16 hex chars; user/source/discovery IDs 24 hex chars;
  proposal/boardroom session IDs are UUIDs; client-chosen project IDs
  are accepted by `PUT`.
- **Source labelling:** AI outputs carry `source` and/or
  `source_type` (`gemini` | `deterministic` | `mixed`) plus LLM
  metadata (`llm` / `llm_metadata`) from the LLMGateway. Deterministic
  fallback output is never labelled as Gemini (ADR-0002). Live Gemini
  is mock-tested only (DEC-OPEN-03 pending; synthetic data only).

### Core shapes

Requirement (seven categories; review status separate from type):
```json
{ "id": "c1",
  "type": "confirmed|unclear|missing|assumed|out_of_scope|contradictory|suggested",
  "status": "pending|approved|rejected|deferred",
  "review_status": "Pending|Accepted|Rejected|Modified|Deferred|Approved",
  "reviewStatus": "<same as review_status>",
  "version": 1, "versions": [ { "version": 1, "review_status": "Pending",
    "title": "…", "detail": "…", "edited_text": "", "reviewer": "system",
    "source": "gemini|deterministic" } ],
  "source": "gemini|deterministic",
  "title": "…", "detail": "…", "evidence": "verbatim quote or \"\"" }
```
Contradictory items may also carry `conflicts_with_evidence`;
suggested items `derived_from`. Missing/suggested evidence is always
`""`; any non-verbatim evidence quote is blanked server-side.

Question:
```json
{ "id": "q1", "requirementId": "u1",
  "kind": "unclear|missing|assumed|contradictory|suggested",
  "question": "…", "options": ["…"], "answer": "" }
```

Analysis result:
```json
{ "title": "…", "summary": "…", "features": ["…"],
  "requirements": [], "questions": [],
  "tech": [{ "area": "…", "choice": "…", "reason": "…" }],
  "counts": { "confirmed": 0, "unclear": 0, "missing": 0, "assumed": 0,
              "out_of_scope": 0, "contradictory": 0, "suggested": 0 },
  "debate": {}, "dependencies": {}, "risk": {},
  "source": "Gemini AI agents via LangGraph (<model>) | built-in engine via LangGraph (Gemini fallback)",
  "source_type": "gemini|deterministic|mixed",
  "model": "<model> (absent when fully deterministic)",
  "agent_sources": { "<node>": "gemini|deterministic" },
  "llm": { "source": "…", "provider": "llm_gateway|null", "model": "…",
           "agent_sources": {}, "calls": [], "total_cost_usd": null,
           "input_tokens": null, "output_tokens": null } }
```

Project: analysis fields plus
`{id, request, owner_id, guest_id, members[], ledger[], createdAt,
updatedAt}` and, as they are produced, `source_ids[]`, `proposal`,
`proposal_versions[]`, `boardroom`, `boardroom_sessions[]`. Extra
fields round-trip through `PUT` (model allows extras), except
`owner_id`/`guest_id`/`members`, which can never be rewritten by
upsert.

Ledger entry:
```json
{ "index": 0, "ts": "…Z", "action": "analysis", "detail": "…",
  "prevHash": "GENESIS", "hash": "<sha256 hex>" }
```
Hash payload: `[index, ts, action, detail, prevHash].join("|")`.

---

## Endpoint index (40)

| # | Method & path | Defined in |
|---|---|---|
| 1 | `GET /api/health` | `main.py` |
| 2 | `POST /api/auth/register` | `main.py` |
| 3 | `POST /api/auth/login` | `main.py` |
| 4 | `POST /api/auth/refresh` | `main.py` |
| 5 | `POST /api/auth/logout` | `main.py` |
| 6 | `GET /api/auth/me` | `main.py` |
| 7 | `POST /api/analyze` | `main.py` |
| 8 | `GET /api/projects` | `main.py` |
| 9 | `GET /api/projects/{project_id}` | `main.py` |
| 10 | `PUT /api/projects/{project_id}` | `main.py` |
| 11 | `DELETE /api/projects/{project_id}` | `main.py` |
| 12 | `POST /api/projects/{project_id}/members` | `main.py` |
| 13 | `GET /api/projects/{project_id}/members` | `main.py` |
| 14 | `POST /api/projects/{project_id}/requirements/{req_id}/review` | `main.py` |
| 15 | `POST /api/ingest` | `main.py` |
| 16 | `POST /api/discovery/sessions` | `main.py` |
| 17 | `GET /api/discovery/sessions/{session_id}` | `main.py` |
| 18 | `POST /api/discovery/sessions/{session_id}/answer` | `main.py` |
| 19 | `POST /api/ledger/verify` | `main.py` |
| 20 | `POST /api/brief/pdf` | `main.py` |
| 21 | `POST /api/qa` | `main.py` |
| 22 | `POST /api/scope-creep` | `main.py` |
| 23 | `POST /api/what-if` | `main.py` |
| 24 | `POST /api/risk` | `main.py` |
| 25 | `WS /api/ws/analyze` | `main.py` |
| 26 | `POST /api/proposal/generate` | `proposal.py` |
| 27 | `POST /api/proposal/section/regenerate` | `proposal.py` |
| 28 | `PUT /api/proposal` | `proposal.py` |
| 29 | `GET /api/proposal/{project_id}` | `proposal.py` |
| 30 | `POST /api/boardroom/sessions` | `boardroom.py` |
| 31 | `GET /api/boardroom/sessions/{session_id}` | `boardroom.py` |
| 32 | `WS /api/ws/boardroom` | `boardroom.py` |
| 33 | `POST /api/change/impact` | `change.py` |
| 34 | `POST /api/change/compare` | `change.py` |
| 35 | `POST /api/change/drift` | `change.py` |
| 36 | `GET /api/change/drift` | `change.py` |
| 37 | `POST /api/quality/generate` | `quality.py` |
| 38 | `POST /api/reports/proposal/pdf` | `pdf.py` |
| 39 | `POST /api/reports/boardroom/pdf` | `pdf.py` |
| 40 | `POST /api/chat` | `chat.py` |

---

## Health & auth

### `GET /api/health`
- **Auth:** none.
- **Response 200:** `{ok: true, service: "BriefBuddy API", version,
  stack: [...], integrations: {mongodb: {configured, connected},
  redis: {configured, connected}, gemini: {configured},
  auth: {jwt_secret_source: "env"|"dev-fallback (INSECURE - set JWT_SECRET)",
  guest_mode: true},
  llm_gateway: {configured, model, circuit_open,
  consecutive_failures}}}`. Booleans/labels only — never secrets.
  `connected` performs a live ping when configured (2 s timeouts).

### `POST /api/auth/register` · `POST /api/auth/login`
- **Auth:** public, rate-limited (`auth` scope).
- **Request:** register `{email, password, name?}`; login
  `{email, password}`. Password minimum 8 characters; email format
  validated; passwords stored as Argon2id hashes.
- **Response 200:** `{user: {id, email, name, role}, access_token,
  refresh_token, token_type: "bearer", expires_in}`. Access-token TTL
  default 900 s (`ACCESS_TOKEN_TTL_SECONDS`, min 60); refresh TTL
  default 7 days (`REFRESH_TOKEN_TTL_SECONDS`, min 3600).
- **Errors:** `400` invalid email / weak password; `409`
  `email_taken` on duplicate register; `401` `invalid_credentials`
  (same error for unknown email and wrong password).
- Register/login also claim pending project invitations addressed to
  that email.

### `POST /api/auth/refresh`
- **Request:** `{refresh_token}`. Rotates the refresh token within
  its family and returns `{user, access_token, refresh_token,
  token_type, expires_in}`.
- **Errors:** `401` invalid/expired/unknown token; presenting an
  already-rotated/revoked token is treated as reuse — the whole
  family is revoked and the response is `401` `refresh_reuse`.

### `POST /api/auth/logout`
- **Request:** `{refresh_token?}` and/or Bearer access token.
  Revokes the refresh family (or all of the user's families when only
  a Bearer token is given). Idempotent for already-invalid tokens.
- **Response 200:** `{ok: true, revoked: <count>}`.

### `GET /api/auth/me`
- **Auth:** Bearer required (`401` for guests).
- **Response 200:** `{user: {id, email, name, role}}`.

## Analysis & projects

### `POST /api/analyze`
- **Auth:** guest or user; rate-limited (`analyze` scope).
- **Request:** `{ "request": "<client request text>" }`
- **Response 200:** `{ "result": <analysis>, "project": <saved
  project> }`. The project carries genesis ledger entries (`analysis`,
  plus `agent debate` when a verdict exists) and the caller's
  `owner_id`/`guest_id`.
- **Errors:** `400` `request_too_short` when stripped text < 20
  chars; `422` on malformed body.
- **Behaviour:** Redis cache consulted first (key
  `briefbuddy:analysis:<sha256(request)>`, TTL 3,600 s; key carries no
  model/engine version); on miss the LangGraph RIE graph runs
  (Gemini via LLMGateway per agent slice, deterministic fallback per
  slice) and the result is cached. A new project is created and saved
  on every call — **not idempotent**.

### `GET /api/projects`
- **Response 200:** `{ "projects": [<project>, …] }` — only projects
  the caller can access (own/member for users, guest-scoped for
  guests), newest first (Mongo side capped at 200, merged with
  in-memory).

### `GET /api/projects/{project_id}`
- **Response 200:** `{ "project": <project> }`
- **Errors:** `404` `not_found` when missing or not visible to caller.

### `PUT /api/projects/{project_id}`
- **Request:** the project object itself, or `{ "project": {...} }`.
  `id` is forced to the path ID; `createdAt` preserved/defaulted;
  `updatedAt` set server-side; requirements normalised (review
  status/version/source backfilled, counts recomputed).
- **Auth:** write access required on an existing project (viewers
  `403`); `owner_id`/`guest_id`/`members` are preserved from the
  stored project and cannot be spoofed. A new project is stamped with
  the caller's ownership.
- **Response 200:** `{ "project": <saved project> }`
- **Errors:** `400` `invalid_project` for non-object bodies. No
  schema/size validation beyond that — arbitrary extra fields stored.
- **Idempotency:** yes (full-object upsert; last write wins).

### `DELETE /api/projects/{project_id}`
- **Auth:** owner only (`403` for non-owners with access, `404` when
  invisible/missing).
- **Response 200:** `{ "ok": true, "deleted": "<id>" }`

### `POST /api/projects/{project_id}/members`
- **Auth:** signed-in owner only (`401` for guests).
- **Request:** `{email, role}` with `role` in
  `owner|editor|viewer` (default `viewer`).
- **Response 200:** `{member, members}`. If the invitee has an
  account the member is `active` immediately; otherwise the
  invitation is `invited` and activates when that address registers
  or logs in. **No email is sent** (no mail integration).
- **Errors:** `400` invalid email/role or inviting yourself.

### `GET /api/projects/{project_id}/members`
- **Auth:** any caller with project access.
- **Response 200:** `{members, owner_id}`.

### `POST /api/projects/{project_id}/requirements/{req_id}/review`
- **Auth:** write access (viewers `403`).
- **Request:** `{status, edited_text?, reviewer?}` where `status` is
  one of `Pending|Accepted|Rejected|Modified|Deferred|Approved`.
- **Response 200:** `{requirement, version, ledger_entry, project}` —
  appends a version record (previous/new status, reviewer, timestamp)
  and a `requirement review` ledger entry; legacy `status` kept in
  sync (`Approved`/`Accepted` → `approved`, etc.).
- **Errors:** `404` when the requirement does not exist; `422` for an
  invalid status value.

## Ingestion & discovery

### `POST /api/ingest`
- **Auth:** guest or user; rate-limited (`analyze` scope).
- **Request:** `multipart/form-data` with `file` (`.txt`, `.md`,
  `.pdf`, `.docx`; max 5 MB) and optional form field `project_id`
  (write access required when given).
- **Validation:** extension allow-list **and** magic-byte signature
  checks; DOCX zip-bomb guards (≤200 entries, ≤20 MB uncompressed)
  and XXE (DOCTYPE/ENTITY) rejection; encrypted PDFs rejected;
  text must be UTF-8 without binary content.
- **Response 200:** `{text, chars, sha256, duplicate, chunks:
  [{index, start, end, text}], source_id, filename, format,
  size_bytes, warnings, source_record}`. Chunks partition the text
  with exact offsets (`text[start:end]` equals the chunk text).
  Identical bytes from the same owner scope return the original
  immutable source record with `duplicate: true`. With `project_id`,
  the source ID is added to the project's `source_ids` and a
  `source ingested` ledger entry is appended.
- **Errors:** `400` `unsupported_type` / `bad_signature` /
  `bad_encoding` / `empty_file` / `encrypted_pdf` / `parse_failed` /
  `unsafe_archive` / `unsafe_xml`; `413` `too_large`. Scanned/image
  PDFs return empty text with an OCR-not-supported warning.

### `POST /api/discovery/sessions`
- **Auth:** guest or user; rate-limited (`analyze` scope).
- **Request:** `{domain, project_id?, analysis?, project?,
  literacy?: "plain"|"technical", use_gemini?: true}`. Domains:
  `ecommerce`, `booking`, `saas`, `mobile`, `portfolio`,
  `enterprise`, `other` (aliases accepted; unknown → `other` tree).
  With `project_id`, the stored project must be visible to the caller
  and supplies the analysis when none is given.
- **Response 200:** the public session, both nested and spread:
  `{session: {...}, id, domain, domain_key, project_id, literacy,
  status: "active"|"complete", next_question, answered, unresolved,
  gaps, progress: {answered, total, percent}, provenance, source,
  model, llm_metadata, createdAt, updatedAt}`. Question order:
  Gemini domain questions (when available) → domain decision tree →
  knowledge gaps from the analysis, deduped and with already-answered
  items suppressed. `next_question` carries plain + technical
  phrasing, options, rationale, priority and `source`.
- Sessions persist in the `discovery_sessions` collection (or
  in-memory fallback), scoped to the creating user/guest.

### `GET /api/discovery/sessions/{session_id}`
- **Response 200:** same public-session shape as create.
- **Errors:** `404` `not_found` when missing or owned by someone else.

### `POST /api/discovery/sessions/{session_id}/answer`
- **Request:** `{question_id, answer}` (answer max 2,000 chars;
  `question_id` may be omitted to answer the current question).
- **Response 200:** session fields plus `{session, provenance:
  {question_id, question, answer, who, when, source,
  question_source, ambiguous}, ledger_event, ambiguous,
  adaptation: {source, llm_metadata?}}` and, when the session is
  linked to an accessible project, `ledger_entry` (a
  `discovery answer` entry appended to that project). Ambiguous
  answers (hedging terms) are flagged; Gemini may insert one tailored
  follow-up next (capped at 8 Gemini questions per session),
  otherwise the deterministic queue continues.
- **Errors:** `400` `empty_answer` / `answer_too_long` /
  `invalid_answer` (numeric questions); `404` unknown session or
  question.

## Ledger, brief & decision tools

### `POST /api/ledger/verify`
- **Request:** `{ "ledger": [<entry>, …] }`
- **Response 200:** `{ "valid": bool, "checked": int, "brokenAt":
  int }` (`brokenAt: -1` when valid). Verifies internal consistency
  of the supplied chain only; an unsigned chain can be recomputed
  wholesale (tamper-evident, not tamper-proof).

### `POST /api/brief/pdf`
- **Request:** `{ "project": <project> }` (a nested `result` is
  merged). Guarded when the payload references a stored project.
- **Response 200:** `application/pdf`, `Content-Disposition:
  attachment; filename="<slug>-brief.pdf"` — 17-section ReportLab
  brief, unknowns marked `TBD`.
- **Errors:** `400` `project_required` for an empty project.

### `POST /api/qa`
- **Auth:** rate-limited (`analyze` scope); guarded payload.
- **Request:** `{ "project": <project>, "question": "…" }`
- **Response 200:** `{answer, citations: [{requirementId, title,
  type, evidence}], source, source_type, model?, llm_metadata}`.
  Gemini grounded answer via LLMGateway when configured (citations
  still from deterministic retrieval); otherwise the retrieval
  answer, including an honest "does not cover" response.
- **Errors:** `400` `question_required` / `project_required`.

### `POST /api/chat`
- **Auth:** optional (guest + logged-in); rate-limited (`analyze`
  scope); BOLA-guarded — a referenced stored project must be
  accessible to the caller (`404` otherwise) and is preferred over
  the client payload as the grounding source.
- **Request:** `{ "message": "…", "history": [{role, content}]`
  (bounded server-side to the last 12 turns, 1,000 chars each),
  `"project": <project>?, "project_id": "…"? , "view": "…" }`.
  Message truncated to 2,000 chars.
- **Response 200:** `{answer, citations: [{requirementId, title,
  type, evidence}], suggested_actions: [{label, view}], source,
  source_type: "gemini|deterministic", model, llm_metadata,
  history_turns_used, project_grounded}`. Gemini via LLMGateway
  (injection-delimited project/history data) when configured;
  deterministic evidence-retrieval + product-help fallback otherwise.
  Citations are always verbatim retrieval evidence, never invented.
- **Errors:** `400` empty message; `404` inaccessible/unknown
  project; `401` invalid Bearer token.

### `POST /api/scope-creep`
- **Request:** `{ "project": <project>, "message": "<new client
  message>" }`
- **Response 200:** `{covered: [{text, verdict: "already-covered",
  reason, matchedRequirementId}], flagged: [{text, verdict:
  "out-of-baseline|previously-deferred", reason,
  matchedRequirementId}], baselineItems, summary}` (deterministic).
- **Errors:** `400` `message_too_short` (< 10 chars) /
  `project_required`.

### `POST /api/what-if`
- **Request:** `{ "project": <project>, "selected": ["add_payments",
  …] }`. Keys: `add_payments`, `add_mobile`, `add_multilingual`,
  `add_ai_chat`, `add_notifications`, `add_admin`, `drop_admin`,
  `drop_accounts` (unknown keys ignored).
- **Response 200:** `{options, selected, baseline: {scopeItems,
  complexity, complexityPoints, readinessScore}, projected: {...},
  deltas: {scope, complexity, risk}, newDependencies, caveat}`
  (deterministic, indicative only).
- **Errors:** `400` `project_required`.

### `POST /api/risk`
- **Request:** `{ "project": <project>, "selected": [] }`
  (`selected` ignored).
- **Response 200:** `{readinessScore: 0–100, complexity:
  "Low|Medium|High", complexityPoints, risks: [{area, level,
  detail}] (≤6), caveat}` (deterministic, indicative only).
- **Errors:** `400` `project_required`.

## Proposal (24 sections)

### `POST /api/proposal/generate`
- **Request:** `{project, use_gemini?: true}`. Guarded payload;
  viewers may generate but the result is not persisted over the
  stored project.
- **Response 200:** `{proposal: {id, project_id, title, version,
  created_at, sections: [{number, key, title, content, source:
  "gemini"|"deterministic", evidence_refs}], section_count: 24,
  approval_status: "Pending", approved_by: null, history, source,
  llm, advisory, persisted}}`. Section keys, in order:
  `executive_summary`, `project_overview`, `objectives`,
  `target_users`, `confirmed_requirements`, `unclear_items`,
  `missing_information`, `contradictions`,
  `technical_recommendations`, `functional_scope`,
  `non_functional_requirements`, `architecture`, `dependencies`,
  `risks`, `security_privacy`, `client_responsibilities`,
  `deliverables_checklist`, `timeline`, `budget_cost_assumptions`,
  `acceptance_criteria`, `definition_of_done`,
  `outstanding_decisions`, `boardroom_results`,
  `human_approval_status`. Unknowns are `Pending/TBD`; Gemini
  sections citing only fabricated evidence are rejected in favour of
  the deterministic text; the human-approval section is never
  LLM-written. When the project exists in the store (and the caller
  may persist), the proposal + history are embedded in the project
  document (`proposal`, `proposal_versions`).

### `POST /api/proposal/section/regenerate`
- **Request:** `{project, section: "<section key>", proposal?,
  use_gemini?: true}`.
- **Response 200:** `{section, llm}`.
- **Errors:** `400` for an unknown section key (valid keys listed).

### `PUT /api/proposal`
- **Auth:** write access when the project is stored (viewers `403`).
- **Request:** `{project_id?, project?, sections: [{key, content}],
  human_approval?: {status, approved_by}, note?}`. Edits create a new
  version with `source: "human_edit"`. Approval changes **only** via
  an explicit `human_approval` payload with a valid status
  (`Approved|Approved with conditions|Rejected|Pending`) and a named
  human in `approved_by`; the approval section is not free-editable
  into an approval.
- **Response 200:** `{proposal}` (new version, full history,
  `persisted` flag).
- **Errors:** `400` unknown section key or invalid `human_approval`.

### `GET /api/proposal/{project_id}`
- **Auth:** caller must have access to the stored project (`404`
  otherwise).
- **Response 200:** `{proposal}` — the proposal embedded in the
  stored project.
- **Errors:** `404` when no proposal is stored for the project.

## Virtual Boardroom

### `POST /api/boardroom/sessions`
- **Request:** `{project, use_gemini?: true}`. Guarded payload;
  viewers may run a review but it is not persisted.
- **Response 200:** `{session: {id, project_id, created_at, agents:
  [7 × {agent_key, agent, focus, strengths, concerns,
  missing_decisions, evidence_refs, score, initial_score,
  revision_note, source}], agent_count: 7, supervisor: {verdict,
  average_score, summary, conditions, unresolved_issues, source},
  challenges: [{from_agent, to_agent, challenge, basis,
  evidence_refs, response, response_evidence_refs, source}],
  verdict, conditions, unresolved_issues, average_score, timeline
  (≤40 events), rounds: {review: 1, challenge_response: 1,
  re_evaluation: 1}, source, llm, disclaimer,
  human_approval_status: "Pending", persisted}}`.
- Stakeholders: Project Manager, Technical Architect,
  Business/Financial Analyst, Security/Privacy, QA, UX/End-User,
  Client Representative, plus a separate Supervisor. Verdicts:
  `Approved`, `Approved with conditions`, `Needs revision`,
  `Not ready` — advisory only; a Gemini `Approved` over open
  unclear/missing/contradictory/unanswered items is downgraded to
  `Approved with conditions`. Agents citing only fabricated evidence
  are replaced by their deterministic review. Sessions are kept in an
  in-process cache and, when persistable, embedded in the project
  (`boardroom`, `boardroom_sessions`).

### `GET /api/boardroom/sessions/{session_id}?project_id=…`
- **Response 200:** `{session}`. Looks in the in-process cache first,
  then the stored project's `boardroom_sessions` (requires
  `project_id` for the latter).
- **Errors:** `404` when missing or owned by another user/guest, or
  when the linked project is not visible to the caller.

## Change & quality

### `POST /api/change/impact`
- **Request:** `{project, change: {type:
  "add|remove|modify|defer|clarify", requirement_id?, description},
  use_gemini?: true}`. Without `requirement_id`, seeds are matched
  from the description by token overlap (top 3, score ≥ 2).
- **Response 200:** `{impact: {change, seed_requirement_ids,
  directly_affected: [{requirement_id, title, type, status, depth,
  via, path}], indirectly_affected: [...], affected_requirement_ids,
  affected_features, affected_deliverables, estimates: {label,
  assumptions, effort_units, timeline_impact_days: {min, max},
  scope_delta_percent, cost_impact: {level,
  relative_scope_change_percent, currency_amount: null, note},
  risk_impact: {level, reason}}, what_if, narrative: {summary,
  risks, recommendations, source}, source, llm, advisory}}`.
  Direct/indirect sets are the transitive closure over dependency
  edges (deterministic); estimates are labelled indicative with
  stated assumptions and never invent a currency figure. Gemini may
  enrich the narrative but can only cite computed affected IDs.
- **Errors:** `400` invalid change type or unknown `requirement_id`.

### `POST /api/change/compare`
- **Request:** `{before: <project>, after: <project>}` (both payloads
  guarded).
- **Response 200:** `{diff: {requirements: {added, removed,
  changed: [{id, fields: {<field>: {before, after}}}]}, questions:
  {...}, proposal_sections: {...}, features: {added, removed},
  counts: {before, after, delta}, summary, source:
  "deterministic"}}`.

### `POST /api/change/drift` · `GET /api/change/drift?project_id=…`
- **Request (POST):** `{project}`. **GET** loads the stored project
  by `project_id` (guarded; `404` when missing/invisible; without
  `project_id` it reports on an empty project).
- **Response 200:** `{drift: {timeline: [{ts, kind:
  "ledger|proposal_version|boardroom", action, detail, …}],
  event_count, baseline: {confirmed_or_approved, requirement_ids},
  current_counts, approved_count, drift_indicators, note, source:
  "deterministic"}}`. The timeline is built only from recorded
  ledger entries, proposal versions and boardroom sessions.

### `POST /api/quality/generate`
- **Request:** `{project, use_gemini?: true}`. Guarded payload.
  Stateless — the result is not persisted.
- **Response 200:** `{quality: {definition_of_done: [...],
  acceptance_criteria: [{id: "AC-<req>", requirement_id, criterion,
  source, status: "pending_review", advisory: true}], test_cases:
  [{id: "TC-<req>-<n>", requirement_id, type, steps, expected,
  source, status: "pending_review", advisory: true}],
  traceability_matrix: [{requirement_id, description, type,
  eligible, criteria, test_ids, coverage_status:
  "covered|uncovered|not_eligible", review_status}],
  coverage: {eligible_requirements, covered_requirements,
  total_requirements, coverage_percent, overall_coverage_percent,
  formula}, uncovered_requirements: [{requirement_id, title, type,
  reason}], source, llm, rejected_gemini_items, advisory}}`.
  Criteria/tests are generated for confirmed or human-approved
  requirements only; Gemini items citing ineligible IDs are rejected
  and counted. Generated items are advisory drafts, not executed
  test results.

## Reports (PDF)

### `POST /api/reports/proposal/pdf`
- **Request:** `{project, proposal?, boardroom?}`. Guarded payload.
  Falls back to the proposal embedded in the project, then to
  deterministic sections labelled as an unsaved draft.
- **Response 200:** `application/pdf`, attachment
  `briefbuddy-proposal.pdf` — project info, executive summary,
  requirements, missing items, clarifications, all 24 proposal
  sections, boardroom findings, decisions, acceptance criteria,
  approval information, version and timestamp. Approval is shown as
  granted only when a human recorded it in the proposal payload.

### `POST /api/reports/boardroom/pdf`
- **Request:** `{project, boardroom?}`. Guarded payload. Falls back
  to the boardroom session embedded in the project.
- **Response 200:** `application/pdf`, attachment
  `briefbuddy-boardroom.pdf` — verdict, supervisor summary,
  conditions, unresolved issues, all seven agent reviews,
  challenges/responses, timeline, approval information. With no
  boardroom session it renders `Pending/TBD — review not run yet`;
  no verdict is fabricated.

## WebSockets

### `WS /api/ws/analyze`
- **Client → server (one message):** `{"request": "<client
  request>", "guest_id"?: "…", "access_token"?: "…"}` (headers
  `Authorization` / `X-Guest-Id` are also honoured).
- **Server → client:** progress events, then one terminal event,
  then close:
  ```json
  { "type": "progress", "agent": "supervisor|requirements|ambiguity|missing_info|tech_advisor|evidence_auditor", "message": "…" }
  { "type": "result", "result": <analysis>, "project": <project> }
  { "type": "error", "error": "…", "code": "…" }
  ```
- **Errors:** invalid token → `error` + close `4401`; rate limit →
  `error` + close `4429`; short request → single `error` + close;
  unexpected failure → `error` naming the exception class only.
- **Caveats:** on a Redis cache hit all six progress events are
  replayed immediately although no agent ran (presentational).
  Progress is also published to Redis channel `briefbuddy:progress`
  best-effort; there is no subscriber endpoint. Long-lived sockets
  need a suitable host (ADR-0005); the frontend falls back to
  `POST /api/analyze`, then to its local engine.

### `WS /api/ws/boardroom`
- **Client → server (one message):** `{"project": {...},
  "use_gemini"?: true, "guest_id"?: "…", "access_token"?: "…"}`.
  The project payload is guarded exactly like
  `POST /api/boardroom/sessions`.
- **Server → client:** `{ "type": "progress", "node":
  "review|challenge|re_evaluate|supervisor", "seq": n, "phase": "…",
  "agent": "…", "event": "…", "ts": "…" }` per timeline event, then
  `{ "type": "final", "session": <boardroom session> }`, then close.
- **Errors:** guard failure → `error` event + close `4401` (auth) or
  `4404` (not found); unexpected failure → `error` naming the
  exception class only.

## Not in the API (honest absences)

- No idempotency keys, cursor pagination, or `ETag`/`If-Match`
  optimistic concurrency.
- No email sending (invitations activate on register/login), no
  password-reset flow, no account deletion endpoint.
- No OCR, no file download endpoint for ingested sources (extracted
  text is returned at ingest time), no subscriber endpoint for the
  Redis progress channel.
- Background analysis (`backend/jobs.py`, ARQ) is an operational
  option only; it is not exposed over HTTP and live ARQ is
  unverified.
