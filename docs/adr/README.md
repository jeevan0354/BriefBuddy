# Architecture Decision Records

Decisions that shape BriefBuddy, recorded with context and consequences.
Status values: **Accepted** (in force), **Proposed** (awaiting decision),
**Superseded** (replaced — link the successor). New decisions get the
next number; never rewrite history — supersede instead.

| ADR | Title | Status |
|---|---|---|
| [ADR-0001](ADR-0001-modular-monolith.md) | Modular monolith over microservices | Accepted |
| [ADR-0002](ADR-0002-deterministic-fallback-labelling.md) | Deterministic fallback with honest source labelling | Accepted |
| [ADR-0003](ADR-0003-guest-mode-optional-auth.md) | Guest mode first, optional accounts with RBAC | Accepted |
| [ADR-0004](ADR-0004-typescript-deferred.md) | TypeScript migration deferred | Accepted (deferred) |
| [ADR-0005](ADR-0005-vercel-serverless-backend-host.md) | Vercel serverless now, long-lived backend host when realtime/workers require it | Accepted |
| [ADR-0006](ADR-0006-synthetic-data-only-gemini.md) | Synthetic data only until Gemini billing/privacy approval | Accepted (gate open) |
