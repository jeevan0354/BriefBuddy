# BriefBuddy — Database & Storage

> Reconciled 2026-12-23 against `backend/store.py` and every caller of
> its document API (`backend/auth.py`, `backend/ingestion.py`,
> `backend/discovery.py`, `backend/main.py`, `backend/proposal.py`,
> `backend/boardroom.py`). **5 MongoDB collections** exist in code;
> everything else is embedded in the project document, held in
> process memory, cached in Redis, or mirrored in the browser.
> Live MongoDB/Redis are **unverified** in this tree — all behaviour
> below is verified on the in-memory fallbacks (64 pytest tests, no
> external services configured).

## Storage tiers

| Tier | When | Durability | Role |
|---|---|---|---|
| MongoDB database `briefbuddy` (5 collections) | `MONGODB_URI` set and reachable | Durable (provider-dependent) | Server-side store for projects, users, refresh tokens, sources, discovery sessions |
| In-process memory dicts | Always (dual-write) | Ephemeral; per-instance; lost on restart/redeploy | Fallback + merge source for listing; also the boardroom session cache |
| Browser `localStorage` | Always (frontend) | Per-browser; user-clearable | Project mirror, guest ID, auth tokens |
| Redis | Upstash REST (`UPSTASH_REDIS_REST_URL`+`UPSTASH_REDIS_REST_TOKEN`) or `REDIS_URL` set and reachable | Cache (TTL), pub/sub (fire-and-forget), fixed-window counters | Analysis cache, progress channel, rate limiting, optional ARQ queue |

There is no SQL database and no object/file storage: uploaded files
are parsed in memory and only the extracted text + metadata are
stored (in `sources`); PDFs are generated on demand and streamed,
never stored.

## MongoDB collections (5)

All collections live in database `briefbuddy`. Documents are plain
JSON dicts keyed by their `id` field, stored with `_id` set to that
ID and `_id` stripped before API responses. Writes are whole-document
`replace_one(..., upsert=True)` — last write wins, no optimistic
concurrency, no partial updates, no MongoDB-side schema validation.
**No application indexes are created by the code** (only the default
`_id` index); lookups by other fields (`users.email`,
`sources.sha256`+`scope`, `refresh_tokens.family`/`user_id`) are
collection scans at current scale.

### 1. `projects` — `store.save_project/get_project/list_projects/delete_project`

One document per project: the full project object.

```json
{
  "_id": "<project id>", "id": "<project id>",
  "title": "…", "request": "<original client request, ≤8000 chars>",
  "summary": "…", "features": ["…"],
  "requirements": [{ "id": "c1", "type": "confirmed", "status": "pending",
                     "review_status": "Pending", "reviewStatus": "Pending",
                     "version": 1, "versions": [ … ], "source": "deterministic",
                     "title": "…", "detail": "…", "evidence": "…" }],
  "questions":    [{ "id": "q1", "requirementId": "u1", "kind": "unclear",
                     "question": "…", "options": ["…"], "answer": "" }],
  "tech":         [{ "area": "…", "choice": "…", "reason": "…" }],
  "counts": { "confirmed": 0, "unclear": 0, "missing": 0, "assumed": 0,
              "out_of_scope": 0, "contradictory": 0, "suggested": 0 },
  "debate": {}, "dependencies": {}, "risk": {},
  "source": "…", "source_type": "gemini|deterministic|mixed",
  "model": "<model> (absent when fully deterministic)",
  "llm": { "agent_sources": {}, "calls": [], "total_cost_usd": null, … },
  "owner_id": "<user id>|null", "guest_id": "<guest id>|null",
  "members": [{ "email": "…", "role": "owner|editor|viewer",
                "user_id": "<id>|null", "status": "active|invited",
                "invited_by": "…", "invitedAt": "…Z" }],
  "source_ids": ["<source id>", …],
  "proposal": { "…24 sections, version, approval_status, history…" },
  "proposal_versions": [ … ],
  "boardroom": { "…latest boardroom session…" },
  "boardroom_sessions": [ … ],
  "ledger": [{ "index": 0, "ts": "…Z", "action": "analysis",
               "detail": "…", "prevHash": "GENESIS", "hash": "<sha256>" }],
  "createdAt": "…Z", "updatedAt": "…Z"
}
```

Notes:
- `proposal`/`proposal_versions` appear after
  `POST /api/proposal/generate` or `PUT /api/proposal` persists;
  `boardroom`/`boardroom_sessions` after a boardroom run persists;
  `source_ids` after ingestion with a `project_id`. Viewers can
  compute proposal/boardroom results but never persist them.
- **Extra fields are allowed** (`Project` model `extra="allow"`, and
  `PUT /api/projects/{id}` stores arbitrary JSON objects), so stored
  documents are not guaranteed to match the shape above; readers are
  defensive (`isinstance` filters throughout). The three ACL fields
  (`owner_id`, `guest_id`, `members`) are the exception: upsert
  preserves them from the stored document.
- `list_projects` merges MongoDB (sorted `createdAt` descending,
  limit 200) with in-memory projects (Mongo wins per ID), then the
  API filters by caller access (RBAC/BOLA).

### 2. `users` — `auth.register/login`, `store.save_doc("users", …)`

```json
{ "_id": "<24 hex>", "id": "<24 hex>", "email": "lowercased, unique by check",
  "name": "…", "role": "owner", "password_hash": "$argon2id$…",
  "createdAt": "…Z" }
```
Email uniqueness is enforced by a read-before-write check in
`auth.register` (no unique index). `password_hash` is Argon2id
(labelled `scrypt$…` fallback only if argon2-cffi is unavailable) and
is never returned by the API (`auth.public_user`).

### 3. `refresh_tokens` — `auth._issue_tokens/refresh/logout`

```json
{ "_id": "<refresh jti>", "id": "<refresh jti>", "user_id": "…",
  "family": "<uuid>", "status": "active|rotated|revoked",
  "createdAt": "…Z", "expiresAt": "…Z", "rotatedAt": "…Z (when rotated)" }
```
One record per issued refresh token, grouped into families.
Presenting a non-`active` token revokes the whole family (reuse
detection). Expired records are not proactively purged.

### 4. `sources` — `ingestion.ingest_upload`

```json
{ "_id": "<24 hex>", "id": "<24 hex>", "sha256": "<hex of file bytes>",
  "scope": "<user id>|guest:<guest id>|guest:anonymous",
  "owner_id": "…|null", "guest_id": "…|null", "project_id": "…|null",
  "filename": "sanitised, ≤160 chars", "format": "txt|md|pdf|docx",
  "size_bytes": 0, "chars": 0, "text": "<extracted text>",
  "immutable": true, "createdAt": "…Z" }
```
Immutable by application convention: re-uploading identical bytes in
the same scope returns the original record (`duplicate: true`) and
never rewrites it. The original file bytes are not stored. Chunks
(exact `[start, end)` offsets, 1,000 chars) are computed at ingest
time and returned in the response; they are not stored separately.

### 5. `discovery_sessions` — `discovery.create_session/answer_session`

```json
{ "_id": "<24 hex>", "id": "<24 hex>",
  "domain": "ecommerce|booking|saas|mobile|portfolio|enterprise|other",
  "domain_label": "…", "project_id": "…|null",
  "literacy": "plain|technical",
  "questions": [ { "id": "…", "question_plain": "…",
                   "question_technical": "…", "options": ["…"],
                   "priority": 0, "condition": {…}|null,
                   "answer_type": "choice|text|number",
                   "rationale": "…", "source": "deterministic|gemini" } ],
  "gaps": [ …knowledge-gap questions… ],
  "answers": { "<question id>": { "answer": "…", "question": "…",
                 "ambiguous": false, "provenance": {…} } },
  "provenance": [ { "question_id": "…", "question": "…", "answer": "…",
                    "who": "…", "when": "…Z", "source": "discovery_answer",
                    "question_source": "…", "ambiguous": false } ],
  "owner_id": "…|null", "guest_id": "…|null",
  "source": "deterministic|gemini", "model": "…|null",
  "llm_metadata": {}, "gemini_question_count": 0,
  "createdAt": "…Z", "updatedAt": "…Z" }
```
Access is scoped to the creating user/guest
(`discovery.session_accessible`); other callers get `404`.

### Not collections (embedded / in-process / stateless)

| Artefact | Where it lives |
|---|---|
| Proposal + version history | Embedded in `projects` (`proposal`, `proposal_versions`); also travels in API payloads for guest/stateless use |
| Boardroom sessions | Embedded in `projects` (`boardroom`, `boardroom_sessions`) + in-process `_sessions` dict in `backend/boardroom.py` (lost on restart; `GET` falls back to the embedded copy when `project_id` is given) |
| Requirement versions | Embedded per requirement (`versions[]`, `version`) inside the project document |
| Decision ledger | Embedded per project (`ledger[]`) |
| Project members/invitations | Embedded per project (`members[]`) — no separate membership collection |
| Quality / change results | Computed statelessly per request, not persisted |
| Debate, dependencies, risk, what-if, scope-creep, Q&A | Computed from the project/analysis; debate/dependencies/risk are stored on the project at analysis time |

## Generic document store contract (`backend/store.py`)

`save_doc(kind, doc)` / `get_doc(kind, id)` / `list_docs(kind,
limit=500)` / `find_doc(kind, **fields)` / `find_docs(kind, **fields)`
/ `delete_doc(kind, id)` implement the same contract for `users`,
`refresh_tokens`, `sources` and `discovery_sessions`: MongoDB
collection named by `kind` when `MONGODB_URI` is configured and
reachable, in-process dict otherwise **and as a mirror** (dual-write),
so a Mongo outage never breaks the workflow. Reads try MongoDB first,
then memory; listing merges both (Mongo wins per ID). Connection
handling: lazy clients, 2 s server-selection/socket timeouts, client
recreated if the env URI changes. Errors never surface to API callers
and secrets are never logged or returned; `store.status()` reports
configured/connected booleans for `/api/health`.

Consequences that must be understood, not papered over:
- On serverless/multi-instance hosting each instance has its own
  memory; without MongoDB a project saved on instance A may 404 on
  instance B, and in-memory state is lost on restart/redeploy.
- Memory is unbounded (no eviction) — a long-lived instance
  accumulates every document it has seen.
- Deletes remove from memory and attempt the Mongo delete; `existed`
  is true if either tier had it. There is no soft-delete or trash.

## Redis (live-unverified)

- **Analysis cache:** key `briefbuddy:analysis:<sha256(stripped
  request)>`, value = JSON analysis, TTL 3,600 s
  (`CACHE_TTL_SECONDS`). Only analyses with non-empty `requirements`
  are served from cache. Known flaw: the key carries no
  model/engine/prompt version, so a fallback analysis can be served
  after Gemini is configured (and vice versa) until TTL expiry. The
  cache stores the analysis, not the project; each analyze call still
  creates a fresh project + ledger.
- **Progress pub/sub:** channel `briefbuddy:progress`, JSON progress
  events, best-effort publish, no persistence, no subscriber
  endpoint.
- **Rate limiting:** fixed-window counters
  `briefbuddy:ratelimit:<scope>:<identity>:<minute-window>` with a
  60 s expiry, when Redis is reachable; in-process token bucket
  otherwise.
- **ARQ jobs:** `backend/jobs.py` can enqueue `analyze_job` via ARQ
  when `REDIS_URL` is set (`arq backend.jobs.WorkerSettings`,
  `max_jobs=4`, `job_timeout=180`); otherwise analysis runs
  in-process and is labelled as such. Live ARQ is unverified and the
  HTTP API does not depend on it.

## Browser localStorage

| Key | Contents |
|---|---|
| `briefbuddy.projects.v1` | JSON array of projects (the browser mirror; effective source of truth in the UI, remote save failures are swallowed) |
| `briefbuddy.guestId.v1` | Stable guest ID sent as `X-Guest-Id` |
| `briefbuddy.auth.v1` | Auth tokens + user when signed in (sent as Bearer; one refresh attempt on 401) |

Risks: quota limits with many/large projects, no encryption,
shared-device exposure, and divergence from server state (no
sync/conflict resolution — last local state wins on next `PUT`).

## Versioning & provenance

- Each project carries `createdAt`/`updatedAt` and an append-only (by
  application convention) SHA-256 hash-chained `ledger` recording
  analysis, debate outcome, requirement reviews, source ingestion and
  discovery answers with timestamps. The chain is tamper-evident, not
  tamper-proof (unsigned; recomputable wholesale).
- Requirements have stable IDs within a project (`c1`, `u1`, `m1`,
  `a1`, `o1`, `x1`, `s1`) assigned by the Evidence Auditor, a
  per-requirement `versions[]` history appended on every human review
  (status transition, edited text, reviewer, timestamp), and a
  `source` label (`gemini`/`deterministic`).
- Analyses record `source`, `source_type`, `model` (when Gemini ran),
  per-agent `agent_sources` and LLM call metadata (`llm.calls` with
  purpose/model/attempts/latency/token counts; cost only when price
  env vars are set, otherwise `null` — never invented). Prompt text
  is not stored.
- Evidence quotes are the provenance anchor for
  confirmed/unclear/assumed/out-of-scope/contradictory items
  (verified verbatim server-side); missing/suggested items have none
  by definition. Ingested sources anchor provenance by SHA-256 +
  exact chunk offsets; discovery answers carry who/when/source
  provenance; proposal sections carry `evidence_refs` and a
  per-section source label; boardroom findings carry
  `evidence_refs`.
- Proposal history (`proposal_versions[]` / `proposal.history`) and
  boardroom sessions give the change-drift timeline its recorded
  events; there is no separate baseline-snapshot collection — the
  baseline is derived from confirmed/approved requirements at query
  time.

## Data retention & deletion

- Project deletion (owner only) removes the memory + Mongo copies;
  the browser copy is removed by the UI action that triggers it.
  Embedded proposal/boardroom/ledger data goes with the project.
- Users, refresh tokens, sources and discovery sessions have no
  deletion endpoint; refresh-token records accumulate (status flips
  to `rotated`/`revoked`, never purged). Redis cache entries expire
  by TTL; pub/sub messages are not retained.
- No backups are configured in code; provider backups and restore
  drills are operational tasks (see [DEPLOYMENT.md](DEPLOYMENT.md))
  and have not been drilled.
- Until DEC-OPEN-03 (Gemini billing/privacy approval) clears, only
  synthetic text may be sent to Gemini (ADR-0006); guest-pool
  projects on a shared deployment should be treated as public.
