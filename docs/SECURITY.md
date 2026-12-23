# BriefBuddy — Security

> Honest posture as of 2026-12-23: BriefBuddy is a **guest-mode demo
> workspace with no authentication**. The controls below separate what
> exists in code today from what is planned with auth/RBAC (in-progress).
> Do not present the current deployment as private or multi-tenant.

## Assets and trust boundaries

Assets: client request text and derived briefs (potentially commercially
sensitive), decision ledger, Gemini API key, MongoDB/Redis credentials,
(planned) user accounts and uploaded documents.

Boundaries (see also [ARCHITECTURE.md](ARCHITECTURE.md)):
1. Browser/internet → API (unauthenticated today).
2. Client text → LLM prompts (untrusted data).
3. LLM output → requirement records (untrusted until audited).
4. API → Gemini/MongoDB/Redis (credentialed egress).
5. Stored projects → other callers (uncontrolled today).

## Threat model (STRIDE summary)

| Threat | Example | Today | Planned mitigation |
|---|---|---|---|
| **Spoofing** | Impersonating a project owner | No identity exists to spoof; all callers are anonymous equals | Auth (JWT), verified email, session revocation |
| **Tampering** | Editing someone else's project via `PUT /api/projects/{id}`; rewriting ledger history | **Possible today** — open write API; ledger is unsigned, chain can be recomputed | Ownership + RBAC + BOLA checks; signed/anchored ledger checkpoints |
| **Repudiation** | "We never agreed to that scope" | Ledger records actions with timestamps but no actor identity | Actor ID on every ledger entry once auth lands |
| **Information disclosure** | `GET /api/projects` lists all projects; guessing/enumerating IDs | **Possible today** by design of guest mode | Per-user listing, 404-forbidden semantics, unguessable IDs, CORS allowlist |
| **Denial of service** | Flooding `/api/analyze` (expensive LLM calls), huge `PUT` bodies, WebSocket exhaustion | Input truncation (8k), timeouts; **no rate limiting, no body-size cap** | Rate limits, quotas/budgets via LLMGateway, body caps, connection limits |
| **Elevation of privilege** | Guest gaining admin | No roles exist; everyone has full access to everything | RBAC (`owner/editor/viewer`), least-privilege service credentials |

## Authentication & authorisation

- **Today:** none. CORS `allow_origins=["*"]`, no cookies, no tokens.
  Guest mode is a deliberate product choice (ADR-0003) with the explicit
  consequence that server-stored data is public.
- **Planned (in-progress):** JWT bearer auth (`JWT_SECRET` env), password
  hashing with argon2/bcrypt, short-lived access tokens + rotating
  refresh tokens, rate-limited auth endpoints, RBAC per project.
- **BOLA (broken object-level authorisation)** is the critical control:
  every project-scoped route (`GET/PUT/DELETE /api/projects/{id}`, PDF,
  Q&A, scope-creep, what-if, risk, and all planned routes) must verify
  the caller may access that project, returning `404` for inaccessible
  IDs to avoid enumeration. List endpoints must scope to the caller.
  Tests for cross-user access are mandatory before auth is claimed done.
- Guest projects created before login: define claim/migration semantics
  explicitly; never silently attach anonymous projects to an account.

## Prompt-injection safeguards

Client text, uploaded documents (planned), boardroom/discovery inputs,
and Q&A questions are all untrusted.

Existing controls:
- System/user prompt separation; base rules instruct agents never to
  invent facts and to copy evidence exactly (`agents.py:_BASE_RULES`).
- Structured JSON output schemas constrain model responses to data
  fields; model text is never executed, rendered as HTML, or used as a
  URL/command.
- Evidence Auditor (pure local logic) blanks any quote not verbatim in
  the request — injected instructions cannot fabricate "client said"
  evidence.
- Slice cleanup + caps bound output size/count; debate/dependency
  enrichment validates requirement IDs (invented IDs dropped).
- Q&A prompt restricts answers to provided findings and requires marking
  unclear/missing/assumed as not agreed; deterministic retrieval fallback
  with citations.
- All user/model text is escaped before rendering (React text rendering;
  XML-escaping in ReportLab PDF via `pdf.py:_esc`).

Planned hardening:
- LLMGateway policy layer: prompt templates versioned in code, injection
  test suite (direct + indirect via documents), output validators per
  agent, token/cost budgets, provider data-retention settings reviewed.
- Treat document-extracted text as untrusted with provenance; never let
  document content alter system instructions or tool behaviour.
- No tools/function-calling with side effects are exposed to the model;
  keep it that way unless a separate threat review approves it.

Residual risk: a crafted request can still steer *classification*
(e.g. burying exclusions) — mitigated by human approval workflow, never
eliminated. The brief must always show evidence so humans can spot it.

## File upload (existing + planned)

- **Today:** `.txt`/`.md` only, read client-side via `FileReader`,
  `accept` attribute only — no server upload, no size cap in code.
  Content becomes request text and inherits the 8,000-char truncation.
- **Planned PDF/DOCX ingestion must include:** extension + MIME +
  magic-byte validation, size limits, parser sandboxing/timeouts,
  zip-bomb/decompression limits for DOCX, malware scanning hook,
  storage outside the web root with generated names, extraction
  provenance, and per-user quotas. Never render uploaded HTML/SVG
  inline; serve downloads with `Content-Disposition: attachment` and
  `X-Content-Type-Options: nosniff`.

## Secrets management

- Secrets live **only** in environment variables: `GEMINI_API_KEY`,
  `MONGODB_URI`, `REDIS_URL`, (planned) `JWT_SECRET`. They are never
  committed, never sent to the browser, never returned by the API
  (`/api/health` returns booleans), and never logged (`store.py`,
  `gemini_client.py`).
- `.env.example` contains placeholders only. Real values are set in the
  hosting dashboard by the project owner (DEPLOYMENT.md).
- Rotation: Gemini key and DB credentials must be rotatable by env change
  + redeploy; planned `JWT_SECRET` rotation must define token invalidation.
- Least privilege: MongoDB/Redis users scoped to BriefBuddy only;
  Gemini key restricted where the provider allows.

## PII-safe logging & privacy

- **Today:** the backend has no structured logging; exception responses
  expose only the exception class name over WebSocket. Request text is
  stored in projects and (when configured) sent to Gemini.
- **Policy until approval:** synthetic/demo data only to Gemini
  (ADR-0006); no real client PII in demos, tests, or fixtures.
- **Planned logging rules:** structured logs with request IDs; never log
  request text, brief content, evidence quotes, tokens, or connection
  strings; log IDs, counts, latencies, source labels, and error classes.
  Redact emails/names if they ever appear in metadata. Define retention
  and deletion (project delete must cascade to documents/reviews).

## Transport & browser security

- HTTPS/WSS in any real deployment; HSTS at the host/CDN layer.
- Planned headers: `Content-Security-Policy` (no inline scripts),
  `X-Content-Type-Options: nosniff`, `Referrer-Policy`, frame controls.
  None are set by the app today — hosting defaults only.
- CORS must move from `*` to an explicit origin allowlist
  (`CORS_ORIGINS`, planned) before credentialed requests exist.
- React escapes rendered text by default; `dangerouslySetInnerHTML`
  must not be introduced for user/model content.

## Ledger integrity — honest limits

The SHA-256 hash chain makes edits to a stored ledger *detectable* when
compared against a trusted copy/head hash. It does **not** prevent a
writer with database/API access from recomputing a fully consistent
forged chain, and entries carry no actor signature. Planned: actor IDs,
periodic signed checkpoints anchored outside the project document, and
verification against the checkpoint — until then, describe it as
tamper-evident, never tamper-proof.

## Abuse & cost controls (planned)

Rate limiting per IP/user on analyze/Q&A/boardroom/discovery, LLM token
budgets and concurrency caps in LLMGateway, request body-size limits,
WebSocket connection/time limits, and alerting on cost/error spikes.
None exist today; an open deployment with a Gemini key is exposed to
cost abuse — another reason live keys require the ADR-0006 gate.

## Security testing checklist (before claiming hardening)

- Cross-user BOLA tests on every project route; role-matrix tests.
- Prompt-injection suite (direct, indirect via documents, Q&A).
- Upload abuse: oversized, mislabelled, zip-bomb, polyglot files.
- XSS payloads in request text through UI, Markdown, and PDF.
- Ledger tamper tests (edit, reorder, truncate, recompute).
- Secret scanning in CI; dependency vulnerability scanning.
- Rate-limit and timeout behaviour under load.

See [TESTING.md](TESTING.md) for the full strategy.
