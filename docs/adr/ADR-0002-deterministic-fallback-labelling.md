# ADR-0002 — Deterministic fallback with honest source labelling

**Status:** Accepted · **Date:** 2026-12-23

## Context
Gemini may be unconfigured, unreachable, rate-limited, or return
malformed output. The workflow must still complete (demo/evaluator use,
offline development), but presenting rule-based output as AI output
would be dishonest and would destroy trust in evidence claims.

## Decision
Every RIE agent slice has a deterministic equivalent
(`fallback_engine.py` / `intelligence.py`). Nodes try Gemini first and
fall back per-agent on any failure; `agent_sources` records the path.
Every analysis carries a `source` label —
`Gemini AI agents via LangGraph (<model>)` or
`built-in engine via LangGraph (Gemini fallback)` — shown in the UI,
stored on the project, and printed in exports. The same pattern applies
to Q&A, debate/dependency enrichment, storage (Mongo→memory→localStorage),
and transport (WebSocket→HTTP→local engine). Fallback behaviour is
tested (`test_analyze_fallback_without_gemini_key`,
`test_analyze_with_mocked_gemini`).

## Consequences
- The product never hard-fails on a missing integration and never
  overclaims which engine ran.
- Two engines must be maintained; quality differences are visible and
  must be explained in UX copy, not hidden.
- Cache must not blur the label: a cached fallback analysis served after
  Gemini is configured is a known flaw (cache key lacks engine/model
  version) to fix in the LLMGateway work.
- New agents (Quality Reviewer, Boardroom, Discovery) must ship with
  deterministic fallbacks or explicit "absent" states — never fabricated
  output.
