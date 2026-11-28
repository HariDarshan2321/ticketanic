# Ticketanic

Spots guest problems in an apartment operator's data before the guest notices, gives each one an owner and a next step, sends it to the right phone, and closes it only when it is really fixed. Built at BIG BERLIN HACK 2026 (Arbio track) on Arbio's invented data pack.

Read `docs/IMPLEMENTATION.md` (scope, demo, architecture) and `docs/TASKS.md` (task ids and **section 1 "Shared contracts", the source of truth**) before you change anything.

## Layout
```
api/                 FastAPI, Python 3.12, uv
  app/contracts/     shared Pydantic models        (shared - reviewed PR only)
  app/db/schema.sql  ClickHouse DDL                (shared - reviewed PR only)
  app/db/client.py   clickhouse-connect wrapper
  app/loader|rules|engine|replay|cards/            Engine
  app/agent|extract|integrations|auth/             AI + integrations
  app/routers/       one file per endpoint group; stubs serve app/fixtures while USE_FIXTURES=true
  playbooks/         playbook cards (YAML)
  tests/
web/                 Next.js App Router, TypeScript, Tailwind, pnpm
docs/                plan, tasks, architecture, API, security, judging; openapi.json (generated)
.claude/agents/      one subagent per area + a read-only reviewer
```

## Commands
| | |
|---|---|
| `make setup` | install API (uv) and web (pnpm) deps, create `.env` |
| `make dev` | API on :8000 (`/docs` for OpenAPI), web on :3000 |
| `make test` | `pytest` + `tsc --noEmit` |
| `make lint` | ruff check + format check, eslint |
| `make openapi` | regenerate `docs/openapi.json` and `web/src/lib/api-types.ts` |
| `make fetch-data` | clone the Arbio data pack to `data/arbio/` (gitignored) |
| `make up` | both services in Docker |

## The contracts rule
`api/app/contracts/` and `api/app/db/schema.sql` are shared. Change them only in a small PR of their own (`contracts/<what>`) that the other two areas review, and run `make openapi` in the same PR. A test fails if `docs/openapi.json` drifts from the code, and CI fails if the web types drift from `docs/openapi.json`.

## Ownership
| Area | Agent | Owns | Tasks |
|---|---|---|---|
| Engine | `ticketanic-engine` | `api/app/{loader,rules,engine,replay,cards}`, `api/app/db/client.py`, routers `radar, cases, sources, input, replay` | E1-E12 |
| Web | `ticketanic-web` | `web/` | W1-W10 |
| AI + integrations | `ticketanic-agent` | `api/app/{agent,extract,integrations,auth}`, `api/playbooks/`, routers `auth, kb, cards, chat, voice, live, webhooks` | A1-A12 |
| Review | `ticketanic-reviewer` | read-only | - |

Never edit another area's paths. `api/app/main.py`, `api/app/settings.py`, `Makefile`, CI and docs are shared: keep edits small and mention them in the PR.

## Coding standards
- Python: ruff (config in `api/pyproject.toml`), full type hints, Pydantic models at every boundary. TypeScript: strict, no `any`, data only via `web/src/lib/api.ts`.
- Every route has a `response_model`. Every rule has a pytest with a fixture from the data pack.
- **No situation ids (S01-S14) or fixed entity ids in non-test code.** Works on any data in the pack's shape.
- **Guardrails in code, not prompts.** The guest agent's output is checked before it is sent; door codes are masked in API responses.
- Guest statements are events (claims), not facts. Nothing goes live without a named approver.
- Every external call has a timeout and a mock / recorded fallback; tests never hit real APIs.
- Comments only for a non-obvious why or a trap. One line.
- **Never commit secrets.** Keys live in `.env` (gitignored); `.env.example` lists them. gitleaks runs in CI.
- Dependencies are pinned; uv (`exclude-newer`) and pnpm (`minimumReleaseAge`) refuse releases younger than two weeks.

## Branches and PRs
- Branch `<area>/<short-desc>` (e.g. `engine/r1-battery-rule`, `web/radar-lanes`, `agent/vonage-webhook`, `contracts/case-metrics`).
- Small PRs, one task id in the title (`feat(engine): E5 R1 battery vs arrival`). Rebase on `main` before pushing; no merge commits.
- CI (lint, test, build, security) must be green. Ask `ticketanic-reviewer` for a review before merge.
