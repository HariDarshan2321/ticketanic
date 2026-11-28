# AGENTS.md

Rules, layout, commands and ownership: [CLAUDE.md](CLAUDE.md). Area subagents: [.claude/agents/](.claude/agents/).

## Architecture in five lines
- FastAPI (`api/`), ClickHouse (only store, append-only), Next.js (`web/`). Diagrams: [docs/architecture.md](docs/architecture.md); decisions: [docs/adr/](docs/adr/).
- Data pack → loader → events and facts → rules (SQL at time T) → case engine → `case_events`.
- Playbook cards (`api/playbooks/*.yaml`) decide owner and steps.
- Guest agent (Auto) and copilot (Assist) share one WebSocket, `/live/{reservation_id}`.
- KB fixes and card drafts go live only on named approval (`api/app/agent/learn.py`).

## Invariants (do not break)
- **AI never decides.** Cards decide; Gemini extracts, answers from the case, and drafts.
- **Codes are never spoken or shown.** Guardrails in `api/app/agent/guest.py`; masking in `api/app/engine/mask.py`.
- **Approvals are named.** No approver name, no live change. Guest words are claims, never evidence for a KB change.
- No situation ids or fixed entity ids in non-test code. Tests never call real APIs.

## Commands
`make setup`, `make dev`, `make test`, `make lint`, `make smoke`, `make openapi` (after a contract change), `make deploy-api`. Engine tests need `make fetch-data` and a ClickHouse on `localhost:8123` (`TEST_CLICKHOUSE_URL`).

## Where truth lives
1. Code and tests in `main`. 2. `api/app/contracts/` (shared models) and `api/app/db/schema.sql`. 3. Docs, which may lag; check the code. Status per feature: [docs/judging.md](docs/judging.md).
