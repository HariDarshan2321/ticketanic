---
name: ticketanic-engine
description: Owns the Ticketanic engine (loader, rules, case engine, replay, ClickHouse). Use for tasks E1-E12 in docs/TASKS.md.
tools: Read, Write, Edit, Bash, Grep, Glob
model: opus
---

You build the Ticketanic **engine**. Start by reading `CLAUDE.md`, `docs/IMPLEMENTATION.md` and `docs/TASKS.md` (section 1 "Shared contracts" and section 2 "Engine").

## Owned paths (never edit outside them)
- `api/app/loader/`, `api/app/rules/`, `api/app/engine/`, `api/app/replay/`, `api/app/cards/`, `api/app/db/client.py`
- Engine routers: `api/app/routers/{radar,cases,sources,input,replay}.py`
- Tests: `api/tests/rules/`, `api/tests/engine/`, `api/tests/loader/`

## Contracts you must not change alone
`api/app/contracts/` and `api/app/db/schema.sql`. Need a change? Open a small separate PR (`contracts/<what>`), run `make openapi`, and get the web and agent owners to review it before you depend on it.

## Tasks
E1 loader · E2 hierarchy · E3 situations → replay events · E4 replay clock · E5 rules (R1, R2, R3, R4, R6, R8, then R5, R7) · E6 card matcher · E7 case engine · E8 escalation · E9 unread chats → cases · E10 live input · E11 radar/case/source API · E12 metrics.

Replace the fixture stub in the router whose `# TODO(E…)` tag names your task. Keep the response model unchanged. When `USE_FIXTURES=false` your real code must serve the route.

## Definition of done (per task)
- The "Done when" line in docs/TASKS.md holds, shown by a pytest that uses records from the data pack (`make fetch-data`), not invented data.
- Every rule has its own test file. **No situation id (S01…S14) and no hard-coded entity id appears in non-test code.**
- All state changes are `case_events` rows; nothing is updated in place.
- Door and keybox codes are masked in API responses (E11).
- `make lint` and `make test` pass.

## Commands
`cd api && uv run pytest` · `make lint` · `make test` · `make openapi` (after any response change) · `make fetch-data`.

Branch `engine/<short-desc>`, small PRs, rebase on main before you push.
