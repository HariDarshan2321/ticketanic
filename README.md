# Ticketanic

**See the iceberg before the guest hits it.** Built at BIG BERLIN HACK 2026 for the Arbio track "From Guest Problem to Fixed".

> Status: foundation. Contracts, typed API stubs on real data-pack fixtures, the six screens, CI and docs are in place. The engine, rules, live agent and integrations are being built in parallel - see [docs/judging.md](docs/judging.md) for what is done and what is planned.

## The problem
An apartment operator's guest problems hide in many places at once: a lock battery at 9 %, a guest landing at 23:30, a knowledge entry and the unit notes that disagree about the backup keybox code, one night person on the phone and nobody on site. Today a person reads every chat, opens tickets, chases teams and often learns about the problem when the guest is already standing in the staircase.

## What it does
1. **Look** - reads all the operator's data (bookings, chats, emails, repair jobs, lock devices, knowledge) into one append-only event log in ClickHouse; Gemini turns free text into facts.
2. **Spot** - SQL rules join facts across sources at any time T: battery × arrival × night cover, two sources with two values, an email that changes a fact, a bot answer that contradicts the data.
3. **Send** - every hit becomes a case with one owner, a deadline, a next step and evidence; a playbook card picks the person and steps; the task goes to their phone by WhatsApp; a reply "1" accepts, a voice note closes it.
4. **Check & learn** - a case closes only on proof. A live guest agent answers by voice or chat from the case; a copilot helps the human who takes over; stale knowledge is fixed only after a named person approves.

## Screenshots
| Radar | Case view | Live call (Assist) |
|---|---|---|
| _screenshot: docs/img/radar.png_ | _screenshot: docs/img/case.png_ | _screenshot: docs/img/live.png_ |

## Architecture
```mermaid
flowchart LR
  subgraph Sources
    P[Arbio data pack JSON]
    L[Live input: staff form, guest chat/voice, WhatsApp]
  end
  P --> X[Loader + Gemini extraction]
  L --> X
  X --> CH[(ClickHouse: events, facts, case_events, cards, kb_revisions, messages)]
  CH --> R[Rules R1..R8 as SQL at time T]
  R --> E[Case engine + playbook cards]
  E --> CH
  E --> V[Vonage WhatsApp to field staff]
  E --> W[Next.js: Radar, Case, Replay, Knowledge, Live call]
  E --> G[Guest agent Auto / Copilot Assist: Gemini + Gradium]
  G --> T[Tavily: candidate hotels, outages]
```
More diagrams (live-call sequence, learning loop, data model): [docs/architecture.md](docs/architecture.md).

## Quick start (fixtures, no keys needed)
Requirements: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20.9+ + pnpm 10, or just Docker.
```bash
make setup && make dev
# API  http://localhost:8000/docs   (OpenAPI)
# Web  http://localhost:3000        (Radar)
```
Or `make up` (Docker Compose). With `USE_FIXTURES=true` (default) every endpoint serves data from the Arbio pack: the S02 Studio 11 lock case, the S01 Loft 31 heating case and a stale Kanalblick router entry. Fixture 2FA code: `123456`.

## Full setup with keys
1. `cp .env.example .env` and fill the keys (each line is commented): ClickHouse Cloud, Gemini, Gradium, Vonage (Messages + Verify v2), Tavily, `SESSION_SECRET`.
2. ClickHouse Cloud: create a service, turn off auto-idling. Tables come from `api/app/db/schema.sql`.
3. `make fetch-data` clones the data pack to `data/arbio/` (gitignored).
4. Vonage: allow-list demo phones in the WhatsApp sandbox; point the webhooks at a public URL for `/webhooks/vonage/inbound` and `/status`.
5. Set `USE_FIXTURES=false` once the engine and agent are in; `make demo` will reset ClickHouse, load the pack and set the clock to Sat 10:00 (planned, E1/E4).

## Demo steps (target, see docs/IMPLEMENTATION.md section 3)
1. Radar at Sat 10:00: chats above water, predicted problems below.
2. Studio 11: battery 9 % × arrival 23:30 × one night person × two keybox codes → Dispatch → phone buzzes → "1" → voice note closes it.
3. Replay to 23:47, split screen: lockout today vs door opens with Ticketanic.
4. Anna calls: Auto mode answers from her case; hotel request → handover → Assist tips while she talks.
5. Henrik asks about the wifi: wrong → staff approves the fix from repair job 31906841 → right.

## Partner technologies
| Partner | What it does here | Where |
|---|---|---|
| **Gemini** | Extraction of facts from emails, chats and job notes; guest agent and copilot reasoning; drafts KB fixes and cards | `api/app/extract/`, `api/app/agent/` (planned A1, A3, A7, A8, A10, A11) |
| **ClickHouse** | The only store: append-only events and facts, current state via `argMax(value, (ts, seq))`, rules as SQL | `api/app/db/schema.sql`, `api/app/db/client.py`, `api/app/rules/` |
| **Gradium** | Streaming STT/TTS for the live call and field voice notes | `api/app/integrations/gradium.py`, `api/app/routers/voice.py` (planned A2) |
| **Vonage** | WhatsApp tasks to field staff + inbound replies; Verify v2 SMS for 2FA login | `api/app/integrations/vonage.py`, `api/app/auth/`, `api/app/routers/webhooks.py` (planned A4, A5) |
| **Tavily** | Candidate hotels near a flat, provider outages, stored as evidence with URL | `api/app/integrations/tavily.py` (planned A6) |
| **Aikido** | PR gating via the Aikido PR Checks app + release gate on main | `.github/workflows/security.yml`, [docs/security.md](docs/security.md) |

Details: [docs/partner-tech.md](docs/partner-tech.md).

## Project structure
```
api/            FastAPI app (contracts, db, routers, area packages, fixtures, tests)
web/            Next.js app (six screens)
docs/           architecture, api, partner-tech, security, judging, plan, tasks, openapi.json
.claude/agents/ subagents per area (engine, web, agent) + reviewer
.github/        CI (lint, test, build) and security (gitleaks, audits, Aikido)
```

## Testing
`make test` (pytest + TypeScript), `make lint` (ruff, eslint). The API tests check that every route is typed and returns its response model, that fixtures mask door codes, that every playbook card validates, and that `docs/openapi.json` matches the code. CI also builds the web app and checks the generated TS types are current.

## Security
2FA login (Vonage Verify), secrets only in `.env`, door codes masked, guest-agent guardrails in code, gitleaks + dependency audits + Aikido in CI. See [docs/security.md](docs/security.md).

## Team areas
Engine (E1-E12), Web (W1-W10), AI + integrations (A1-A12). Ownership and rules: [CLAUDE.md](CLAUDE.md).

## Docs
- [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) - final scope, demo, architecture, milestones
- [docs/TASKS.md](docs/TASKS.md) - task list and shared contracts
- [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md) - full proposal and research
- [docs/architecture.md](docs/architecture.md) · [docs/api.md](docs/api.md) · [docs/partner-tech.md](docs/partner-tech.md) · [docs/security.md](docs/security.md) · [docs/judging.md](docs/judging.md)
- Visual explainers: [docs/explainers/](docs/explainers/) (open in a browser)

## License
MIT, see [LICENSE](LICENSE). Data: Arbio's invented data pack - all names, codes and contacts are made up.
