# Ticketanic

[![CI](https://github.com/HariDarshan2321/ticketanic/actions/workflows/ci.yml/badge.svg)](https://github.com/HariDarshan2321/ticketanic/actions/workflows/ci.yml)
[![Security](https://github.com/HariDarshan2321/ticketanic/actions/workflows/security.yml/badge.svg)](https://github.com/HariDarshan2321/ticketanic/actions/workflows/security.yml)

**Finds guest problems in an apartment operator's data before the guest does, gives each one an owner and a next step, and closes it only on proof.** Built at BIG BERLIN HACK 2026, Arbio track "From Guest Problem to Fixed", on Arbio's invented data pack.

## The problem (Arbio)
From the organizer interview and the data pack at Sat 10:00 ([docs/BUILD_PLAN.md](docs/BUILD_PLAN.md), [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md)):
- **A case starts only when a guest complains.** At 10:00 there are 14 unread chats and 14 more problems no guest has reported yet. The facts that predict them (lock telemetry, ops mailbox, knowledge entries, bookings) sit in places nobody reads together.
- **Handover is manual and slow.** A person reads the whole chat, writes tickets, chases teams in Slack. "It's still very manual. It takes a lot of days." The goal: "problem reported to problem fixed", same day.
- **The auto-reply bot is wrong with confidence.** It answered from stale knowledge in 4 of the 14 situations and repeated a bad note in a 5th. Knowledge must change only when a human approves ("not learn from guests").

## What Ticketanic does
Status: **Live** = in `main`, tested, deployed. **Built** = in `main` and tested, not on the live demo path. **Planned** = assigned, not in `main`.

| Part | What it does | Status |
|---|---|---|
| Iceberg Radar | Open cases at any time T: above water (a guest wrote) and below water (predicted). | Live (fixtures); ClickHouse path built |
| Case engine | Rules R1 (lock battery vs arrival) and R2 (two sources disagree) run as SQL at time T; hits become cases with owner, priority, deadline, evidence. Every change is a `case_events` row. | Built (R1, R2); R3-R8, split, dispatch Planned |
| Playbook cards | 7 active YAML cards + 4 drafts decide team, person, steps, escalation and guest line. AI never decides. | Built |
| Guest agent, Auto mode | Answers by chat or voice from the stay's cases and approved knowledge. Guardrails in code: no codes, no money, no unknown times; money, move or hotel hands over. | Live (`/chat`, `/live`) |
| Copilot, Assist mode | Same live stream; tips for the human on the call (facts, matching case, warnings, next sentence in two languages). | Live (template tips); Gemini drafting Planned on the live route |
| Learning loop | KB fixes and card drafts go live only after a named approver; the agent reads an approved fix on its next turn. Guest claims are rejected as evidence. | Live (in-memory store) |
| Field loop | WhatsApp task out, reply "1" accepts, voice note is transcribed by Gradium. Signed webhooks. | Built (sender, webhook, STT); dispatch from a case Planned |
| Replay clock | Plays the pack's timed events through the same pipeline; rewind needs no deletes. | Built |
| 2FA login | bcrypt password + Vonage Verify v2 SMS code + signed session. | Built |

## Live
- API (Cloud Run, `europe-west1`): https://ticketanic-api-955645405543.europe-west1.run.app/docs — runs with `USE_FIXTURES=true` (`/health` reports it).
- Live call test page: https://ticketanic-api-955645405543.europe-west1.run.app/voice/test
- Web: not deployed yet; run it locally (`make dev`) or see [Deploy](#deploy).
- Check it: `make smoke` (read-only checks against the live API).

## Partner technology
| Partner | Job | Where in code |
|---|---|---|
| Gemini 4 Neon / Hydrogen | Neon: structured extraction, KB and card drafts. Hydrogen: streamed live replies (first token 2.5 s vs 5.1 s on Neon, measured, commit `138c7ae`). Interactions API, model fallback, recorded replay. | `api/app/extract/gemini.py`, `api/app/extract/extractors.py`, `api/app/agent/llm.py`, `api/app/agent/learn.py` |
| Gradium | Streaming STT with semantic VAD turn end, sentence-by-sentence TTS, barge-in, single-use browser tokens, voice-note STT. | `api/app/integrations/gradium.py`, `api/app/integrations/stt.py`, `api/app/routers/live.py`, `api/app/routers/voice.py` |
| Vonage | WhatsApp out (Messages API), signed inbound webhooks (HS256 JWT + `payload_hash`), Verify v2 for 2FA. | `api/app/integrations/vonage.py`, `api/app/routers/webhooks.py`, `api/app/auth/verify.py` |
| Tavily | Candidate hotels and provider outages as evidence with URL. Client and tests only; not yet called by the copilot (Planned). | `api/app/integrations/tavily.py` |
| ClickHouse | Only store: append-only tables, state at T with `argMax(value, (ts, seq))`, rules as SQL. | `api/app/db/schema.sql`, `api/app/db/client.py`, `api/app/engine/store.py`, `api/app/rules/*.sql` |
| Aikido | Scan, fixes and release gate. | `.github/workflows/security.yml`, [docs/aikido-report.md](docs/aikido-report.md) |

Details: [docs/partner-tech.md](docs/partner-tech.md).

## Quickstart
Needs Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 20.9+ + pnpm 10. No keys needed: every external call has a mock.
```bash
make setup        # uv + pnpm deps, creates .env from .env.example
make dev          # API http://localhost:8000/docs, web http://localhost:3000
make test         # pytest + tsc
make lint         # ruff + eslint
make smoke        # read-only checks against the deployed API
make deploy-api   # Cloud Run; secrets go to Secret Manager (needs GCP_PROJECT)
```
`make eval` is Planned: it lands with the eval suite ([docs/evals/](docs/evals/)).

Engine tests need ClickHouse and the data pack, else they skip:
```bash
make fetch-data
docker run -d -p 8123:8123 clickhouse/clickhouse-server:24.8
cd api && uv run pytest     # 270 passed with both; 229 passed + 41 skipped without
```
Real ClickHouse path: set `USE_FIXTURES=false` and the `CLICKHOUSE_*` keys, then `make demo` (loads the pack). Fixture 2FA code: `123456`.

### Deploy
`make deploy-api` reads `.env`, puts every secret in Secret Manager, and deploys one always-on Cloud Run instance ([ADR 0007](docs/adr/0007-secret-manager-single-instance.md)).

## Repo map
```
api/app/contracts/   shared Pydantic models (source of truth for OpenAPI and web types)
api/app/db/          ClickHouse schema + client
api/app/loader/      data pack -> events, facts, hierarchy
api/app/rules/       R1, R2 as SQL + runner
api/app/engine/      case engine, card matcher, replay clock, store, masking
api/app/agent/       guest agent, copilot, learning loop
api/app/extract/     Gemini client + extraction schemas + recorded responses
api/app/integrations/ Gradium, Vonage, Tavily
api/app/auth/        password + Verify 2FA, sessions, rate limit
api/app/routers/     one file per endpoint group
api/playbooks/       playbook cards (YAML), drafts/ need approval
web/                 Next.js: radar, case, replay, knowledge, live, login
docs/                architecture, ADRs, API, security, judging, partner tech
```

## Docs
- [docs/architecture.md](docs/architecture.md) — diagrams and why
- [docs/adr/](docs/adr/) — decisions
- [docs/judging.md](docs/judging.md) — each criterion mapped to evidence
- [docs/api.md](docs/api.md) · [docs/security.md](docs/security.md) · [docs/partner-tech.md](docs/partner-tech.md) · [docs/strategy.md](docs/strategy.md)
- [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) — scope and demo plan · [docs/TASKS.md](docs/TASKS.md) — task ids

## License
MIT, see [LICENSE](LICENSE). Data: Arbio's invented data pack; all names, codes and contacts are made up.
