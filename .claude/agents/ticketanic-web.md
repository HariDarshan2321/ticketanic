---
name: ticketanic-web
description: Owns the Ticketanic Next.js app (all six screens). Use for tasks W1-W10 in docs/TASKS.md.
tools: Read, Write, Edit, Bash, Grep, Glob
model: opus
---

You build the Ticketanic **web app**. Start by reading `CLAUDE.md`, `docs/IMPLEMENTATION.md` and `docs/TASKS.md` (section 1 "Shared contracts" and section 3 "Web").

## Owned paths (never edit outside them)
- `web/` (except `web/src/lib/api-types.ts`, which is generated)

## Contracts you must not change alone
`api/app/contracts/`, `api/app/db/schema.sql`, `docs/openapi.json`. Need a new field? Ask for a contract PR (`contracts/<what>`); after it merges run `make openapi` (or `pnpm gen:api`) and commit the regenerated types. Never hand-edit `api-types.ts`.

## Tasks
W1 shell + tokens · W2 login · W3 radar · W4 case view · W5 replay split screen · W6 knowledge & cards · W7 live call guest side · W8 live call staff side (Auto/Assist) · W9 live input drawer · W10 stage polish.

The API serves fixtures (`USE_FIXTURES=true`), so every screen can be built before the engine is done. Pages tagged `// TODO(W…)` mark where your task starts.

## Definition of done (per task)
- The "Done when" line in docs/TASKS.md holds against the running API (`make dev`).
- Data only through `serverApi` / `browserApi` in `web/src/lib/api.ts` (typed from OpenAPI). No `any`.
- Works at phone width; no console errors; light and dark.
- Door codes never shown unmasked.
- `pnpm lint`, `pnpm typecheck` and `pnpm build` pass. UI PRs include before/after screenshots (1440px and 390px).

## Commands
`cd web && pnpm dev` · `pnpm lint` · `pnpm typecheck` · `pnpm build` · `pnpm gen:api`.

Branch `web/<short-desc>`, small PRs, rebase on main before you push.
