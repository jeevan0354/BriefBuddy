# ADR-0004 — TypeScript migration deferred

**Status:** Accepted (deferred) · **Date:** 2026-12-23

## Context
The frontend is React + Vite + Tailwind + shadcn/ui in plain JSX/
JavaScript (`components.json` `"tsx": false`; no `tsconfig`, no type
checking in build). Contracts with the backend are enforced by Pydantic
models server-side and by convention client-side. A TypeScript migration
would improve refactor safety across the growing panel surface, but it
competes directly with feature work (boardroom, discovery, auth,
ingestion) and risks a long half-migrated state.

## Decision
**Defer the TypeScript migration.** Ship in-progress systems in JSX/JS,
keeping API contracts documented in [API.md](../API.md) and validated by
Pydantic on the backend. Revisit when the frontend shell/panels stabilise
or a contract-drift defect demonstrates the cost — then migrate
incrementally (allowJs, leaf modules first, `src/lib/*` before
components), never as a big-bang rewrite.

## Consequences
- Faster feature delivery now; contract drift is mitigated by docs,
  backend validation, and planned frontend parity/contract tests.
- New frontend code should keep shapes explicit (JSDoc typedefs for
  requirement/question/project where practical) to ease later migration.
- This ADR is an outstanding gate in MASTER_STATUS until superseded by
  a migration plan or a decision to stay on JavaScript.
