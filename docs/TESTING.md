# BriefBuddy — Testing Strategy

> Existing coverage is 15 backend tests. Everything else below is the
> strategy for in-progress/planned work — not a claim it exists.
> Status per area: [MASTER_STATUS.md](MASTER_STATUS.md) Phase 8.

## Principles

1. **Deterministic first.** The fallback engine and intelligence layer are
   pure functions — they must be exhaustively testable without network,
   keys, or databases. Tests delete `GEMINI_API_KEY`/`MONGODB_URI`/
   `REDIS_URL` by default (existing autouse fixture).
2. **Mock the LLM, verify the contract.** Gemini is mocked at
   `backend.gemini_client.call_json`; tests assert schema handling,
   evidence auditing, and source labelling — not model quality. Live
   model evaluation is a separate, synthetic-data-only activity
   (ADR-0006).
3. **Honesty tests.** Source labels, `TBD` unknowns, fallback behaviour,
   and caveats are asserted, so the product cannot silently overclaim.
4. **No test needs a secret.** CI must pass with zero env vars.

## Existing test inventory (verified)

`tests/test_api.py` (413 lines) + `tests/conftest.py` (path setup).
Run: `pip install -r requirements-dev.txt && pytest tests/ -q`.
Fixture request: bakery website with ordering/UPI/login/dashboard.

| # | Test | Covers |
|---|---|---|
| 1 | `test_health` | `/api/health` shape, stack mentions LangGraph, integrations all unconfigured |
| 2 | `test_analyze_fallback_without_gemini_key` | Five-bucket types present, counts, debate/dependencies/risk, questions, tech, `built-in engine` + `LangGraph` source, verbatim evidence, missing evidence empty, genesis ledger (2 entries), project fetch/list round-trip |
| 3 | `test_analyze_short_request_is_400` | <20 chars ⇒ 400 with guidance message |
| 4 | `test_analyze_with_mocked_gemini` | Mocked slices incl. invented evidence quote blanked by auditor, Gemini source label, debate source, invented dependency ID dropped, question relinking, tech passthrough |
| 5 | `test_ledger_verify_valid_and_tamper_detected` | Valid chain verifies; tampered entry detected at index 0 |
| 6 | `test_pdf_endpoint_returns_pdf_bytes` | `application/pdf`, attachment disposition, `%PDF` magic, size >1 KB |
| 7 | `test_websocket_progress_then_result` | Six progress events in node order, then result with project+ledger |
| 8 | `test_websocket_short_request_errors` | WS error event for short request |
| 9 | `test_project_upsert_and_delete` | PUT rename round-trip, DELETE, subsequent GET 404 |
| 10 | `test_assumed_and_out_of_scope_categories` | ≥3 assumed, 1 out-of-scope with verbatim evidence, pending status, confirm questions, debate dissent/stages, risk caveat |
| 11 | `test_qa_grounded_with_citations` | Answer mentions UPI, citations verbatim, unknown topic ⇒ "does not cover", empty question ⇒ 400 |
| 12 | `test_scope_creep_radar` | previously-deferred + out-of-baseline flagged, already-covered detected |
| 13 | `test_what_if_and_risk_endpoints` | Projected scope/complexity up with additions, down with drops, new dependencies, readiness bounds, complexity enum |
| 14 | `test_brief_has_17_sections` | 17 numbered sections, titles, out-of-scope content, ledger line, honest `TBD` present |
| 15 | `test_pdf_contains_17_sections` | PDF contains the 17 section headings |

Gaps in existing coverage: no frontend tests, no e2e, no live
Mongo/Redis/Gemini tests, no auth tests (no auth), no upload tests,
no accessibility/responsive checks, single fixture domain (bakery).

## Strategy by layer

### Unit
- Backend pure logic: fallback slices, intelligence functions, ledger,
  brief assembly, slice cleanup, caps/dedupe — table-driven cases per
  rule (each `AMBIGUOUS`/`MISSING_CHECKS`/`ASSUMPTION_RULES` entry).
- Frontend: component tests (Vitest + Testing Library, planned) for
  requirement cards, question answering, status transitions, brief
  rendering; parity tests between `src/lib/*` mirrors and backend
  engines on shared fixtures (closes MASTER_STATUS 4.7 drift risk).
- New modules (boardroom, discovery, contradiction, categories,
  traceability): unit tests for validators (unknown-ID dropping,
  severity enums, staleness) with mocked LLMGateway.

### Integration
- API contract tests per endpoint in [API.md](API.md): success, 400/404/
  422, auth/role matrix once auth lands.
- Store integration against ephemeral MongoDB/Redis (testcontainers or
  CI services) — including failure injection (DB down ⇒ memory fallback,
  cache miss paths, TTL, pub/sub delivery). Live-service verification is
  an outstanding gate; integration tests are how it closes.
- WebSocket integration: progress order, cache-hit behaviour, disconnect
  mid-analysis, error envelope.
- Ingestion integration: PDF/DOCX fixtures (valid, corrupt, oversized,
  scanned/image-only) with provenance assertions.

### End-to-end
- Browser e2e (Playwright, planned) for journeys J1–J4 in
  [PRODUCT.md](PRODUCT.md): paste → analyse (fallback mode) → clarify →
  approve → export Markdown/PDF; scope-creep and what-if flows;
  localStorage persistence across reload; backend-down local-engine mode.
- Demo-script smoke test mirroring [DEMO_SCRIPT.md](DEMO_SCRIPT.md) so
  the canonical walkthrough is proven, not hoped.

### Agent evaluation
- Golden set of synthetic requests across domains (e-commerce, booking,
  SaaS, services) with labelled buckets/questions; metrics: evidence
  precision (must be 100% post-audit), bucket precision/recall,
  question coverage, assumed-item precision, boardroom seeded-risk
  detection. Run on prompt/model changes; synthetic data only until
  ADR-0006 gate clears.

### Security
- BOLA/role-matrix tests on every project route (mandatory with auth).
- Prompt-injection suite: direct instructions in request text, indirect
  via uploaded documents, Q&A exfiltration attempts; assert evidence
  integrity and no instruction following.
- XSS payloads through UI/Markdown/PDF; upload abuse (magic-byte
  mismatch, zip bombs, oversized); ledger tamper variants; secret
  scanning + dependency audit in CI. Checklist: [SECURITY.md](SECURITY.md).

### Reliability & performance
- Timeout/retry behaviour: slow Gemini, Redis/Mongo latency injection,
  WebSocket drop → HTTP → local cascade timing.
- Load: concurrent analyses, cache hit ratio, LLM budget enforcement
  (LLMGateway), memory growth of in-process store.
- Soak: long-lived instance with project churn; ledger verify on large
  chains.

### Accessibility & responsive
- Automated a11y (axe) on main views + keyboard-only journey J1,
  focus visibility, contrast in dark bento UI, screen-reader labels for
  agent progress and status changes.
- Responsive matrix: small phone, tablet, desktop widths; tab panels,
  dependency graph, and brief export usable at each. No evidence exists
  today — record device/browser results when run.

## CI (planned — does not exist today)

On every push/PR: backend `pytest`, frontend build (`npm run build`),
lint/format once configured, secret scan, dependency audit. E2E and
eval suites on merge to main. A green run with zero secrets is the
baseline gate; live-service checks are separate, explicitly labelled
jobs that never block on production credentials.

## Definition of done for in-progress features

Code + unit/integration tests + API.md/DATABASE.md contract updated +
MASTER_STATUS row moved with evidence + (for user-facing flows) e2e or
demo-script coverage. "Works on my machine with a live key" is not done.
