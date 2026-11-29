# Ticketanic

[![CI](https://github.com/HariDarshan2321/ticketanic/actions/workflows/ci.yml/badge.svg)](https://github.com/HariDarshan2321/ticketanic/actions/workflows/ci.yml)
[![Security](https://github.com/HariDarshan2321/ticketanic/actions/workflows/security.yml/badge.svg)](https://github.com/HariDarshan2321/ticketanic/actions/workflows/security.yml)

**Finds guest problems in an apartment operator's data before the guest does, gives each one an owner and a next step, and closes it only when a person verifies the fix.** Built at BIG BERLIN HACK 2026, Arbio track "From Guest Problem to Fixed", on Arbio's invented data pack.

## Demo video
Video (2 min): _link added on submission_ · Runbook: [docs/demo-script.md](docs/demo-script.md) · Guest page: [before / after](docs/screenshots/)

## Judge it in 4 minutes
1. Open https://ticketanic-web-tjuf7he3ma-ew.a.run.app/login and click **Jury login (no password, no SMS)**.
2. **Radar**: above water (a guest wrote) and below water (found in the data first).
3. Open "23:30 today: Daniel Okafor may be locked out…": evidence, playbook steps with owners, **Dispatch** (WhatsApp), **Verify fix**.
4. **Assistant** (Tic, the ops agent): "Which urgent cases are open?" or "The entry door of Lindenhof front building is broken, tell all guests in that building to use the back gate."
5. **Knowledge**: the bot truth meter and knowledge fixes that wait for a named approver.

## The problem (Arbio)
From the organizer interview and the data pack at Sat 10:00 ([docs/BUILD_PLAN.md](docs/BUILD_PLAN.md), [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md)):
- **A case starts only when a guest complains.** At 10:00 there are 14 unread chats, and more problems that no guest has reported yet. The facts that predict them (lock telemetry, ops mailbox, knowledge entries, bookings) sit in places nobody reads together.
- **Handover is manual and slow.** A person reads the whole chat, writes tickets, chases teams in Slack. "It's still very manual. It takes a lot of days." The goal: "problem reported to problem fixed", same day.
- **The auto-reply bot is wrong with confidence.** It answered from stale knowledge in 4 of the 14 situations and repeated a bad note in a 5th. Knowledge must change only when a human approves ("not learn from guests").

## What Ticketanic does
Status: **Live** = in `main` and on the public demo (real mode). **Built** = in `main` and tested, not shown on the public demo. **Planned** = not in `main`.

| Part | What it does | Status |
|---|---|---|
| Iceberg Radar | Open cases at time T: above water (a guest wrote) and below water (predicted). On the data pack at 10:00 it shows 13 above and 6 below. | Live |
| Case engine | Rules as SQL at time T: R1 lock battery vs arrival, R2 two sources disagree, R3 ops email changes a fact, R4 bot claim vs data, R5 double booking (two paid stays overlap on one flat), R8 repeat fault, E9 unread chat. Hits become cases with owner, priority, deadline, evidence. Re-plan splits a delayed case. Every change is a `case_events` row. | Live (R1–R5, R8, E9, split); R6–R7 Planned |
| Dispatch and escalation | `POST /cases/{id}/dispatch` sends a WhatsApp task; reply "1" accepts, a voice note marks steps done; the escalation timer moves a case to the card's team. | Live; fixture mode keeps case state in memory |
| Live input | `POST /input`: staff add a guest message, device value, booking or note; the engine re-plans. | Built |
| Playbook cards | 4 active YAML cards (R1 lock battery, R3 building emergency, R4 wifi, R8 own boiler) + 8 drafts in `api/playbooks/drafts/` set team, steps, escalation and guest line. Drafts need approval; some wait for R6–R7. AI never decides. | Built |
| Guest agent, Auto mode | Answers by chat or voice from the stay's cases and approved knowledge. Guardrails in code: no codes, no money, no unknown times, no claims of actions that did not happen, no unsafe advice; money, move or hotel hands over. | Live (`/chat`); voice built, hidden in the UI for judging (`VOICE_ENABLED` in `web/src/lib/features.ts`) |
| Copilot, Assist mode | Same live stream; tips for the human on the call (facts, matching case, warnings, candidate hotels from Tavily, next sentence). | Built (voice UI hidden for judging) |
| Learning loop | KB fixes and card drafts go live only after a named approver; the agent reads an approved fix on its next turn. Guest claims are rejected as evidence. A stale-KB rule hit drafts a KB fix; a case closed without a card drafts a card. | Live (in-memory store) |
| Ops assistant (Tic) | Staff ask about cases and command actions by text or voice (`/ops/assistant`): dispatch, escalate, note, close, approve a KB fix, and **message every guest staying in a building** (for example a broken entry door). Each write runs only after the staff member confirms. | Live |
| Incoming channels | `POST /channels/inbound` takes guest messages from any booking channel or PMS; Vonage webhooks take WhatsApp replies; the guest link takes chat and reports. Case changes can go out to Slack or a signed webhook (`api/app/integrations/notify.py`, off until configured). | Live |
| Guest page | Signed link `/g/[token]` in the layout of Arbio's own guest reservation page: stay dates, then a Support section with report a problem (photo, danger flag) and chat; case status after a report. | Live |
| Night brief, truth meter, ops metrics | `GET /briefs/night` spoken handover brief; `GET /metrics/truth` how often the bot was wrong vs data; `GET /ops/metrics` case flow numbers (web `/ops/metrics`). | Live |
| Replay clock | Plays the pack's timed events through the same pipeline; rewind needs no deletes. | Live |
| Login | bcrypt password + Vonage Verify v2 SMS code + signed session. For judging, a **Jury login** button skips both while `JURY_LOGIN_OPEN=true`. | Live |
| Evals | `make eval`: 42-case golden set on recorded Gemini output, runs in CI. Last result: 42/42 pass, 0 code leaks, p50 1.5 s ([docs/evals/results.md](docs/evals/results.md)). | Built |

How a case closes: when the field person reports all steps done (WhatsApp or voice note), the case shows "Fix reported — verify". A staff member clicks **Verify fix** (and ticks "Guest informed" when the guest was told); the case then closes with the card's `close_as` (for example `prevented`). Staff can also close a case by hand.

## Live demo
- Web: https://ticketanic-web-tjuf7he3ma-ew.a.run.app — click **Jury login** on the login page (staff normally log in with a password and an SMS code).
- API: https://ticketanic-api-955645405543.europe-west1.run.app/docs (`/health` is public; staff routes return 401 without a session).
- Check it: `make smoke` (read-only checks against the live API).

**The public demo runs real mode** (`/health` shows `use_fixtures:false`): the data pack ships inside the image at deploy and the engine warms at boot. Fixture mode (`USE_FIXTURES=true`, snapshot in `api/app/fixtures/`) is the local default. For real mode locally set `USE_FIXTURES=false` and the `CLICKHOUSE_*` keys, then `make demo`.

## Known limitations
- Rules R6–R7 are not built, so the drafts that depend on them cannot fire.
- Booking.com and Airbnb have no outbound API here: Tic's building message is stored per guest and marked `delivery: mocked`; guests do not see past messages on their page yet.
- The **Jury login** button is public on purpose for judging; set `JURY_LOGIN_OPEN=false` after.
- For guest-reported cases the API does not yet require "guest informed" before closing.
- Standalone: no write-back to Arbio's systems (knowledge base, chat tool, ticket hub). It can integrate later through the API.
- One API worker only: the replay clock and event `seq` are per process; learning-loop approvals are kept in memory.

## Partner technology
| Partner | Job | Where in code |
|---|---|---|
| Gemini 4 Neon / Hydrogen | Neon: structured extraction, KB and card drafts. Hydrogen: streamed live replies (first token 2.5 s vs 5.1 s on Neon, measured, commit `138c7ae`). Interactions API, model fallback, recorded replay. | `api/app/extract/gemini.py`, `api/app/extract/extractors.py`, `api/app/agent/llm.py`, `api/app/agent/learn.py` |
| Gradium | Streaming STT with semantic VAD turn end, sentence-by-sentence TTS, barge-in, single-use browser tokens, voice-note STT. | `api/app/integrations/gradium.py`, `api/app/integrations/stt.py`, `api/app/routers/live.py`, `api/app/routers/voice.py` |
| Vonage | WhatsApp out (Messages API, real sends only to `DISPATCH_PHONES`), signed inbound webhooks (HS256 JWT + `payload_hash`), Verify v2 for 2FA. | `api/app/integrations/vonage.py`, `api/app/routers/webhooks.py`, `api/app/auth/verify.py` |
| Tavily | Candidate hotels near the flat, labelled as candidates with URL. The copilot calls it when the guest asks for a hotel (`lookups.hotel_tip`). | `api/app/integrations/tavily.py`, `api/app/agent/lookups.py` |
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
`make eval` runs the guest agent golden set on recorded Gemini output (no network); CI runs it too ([docs/evals/](docs/evals/)).

Engine tests need ClickHouse and the data pack, else they skip:
```bash
make fetch-data
docker run -d -p 8123:8123 clickhouse/clickhouse-server:24.8
cd api && uv run pytest     # without ClickHouse and the pack, the engine tests skip; CI runs them all with ClickHouse
```
Real ClickHouse path: set `USE_FIXTURES=false` and the `CLICKHOUSE_*` keys, then `make demo` (loads the pack). Fixture 2FA code: `123456`.

### Deploy
`make deploy-api` reads `.env`, puts every secret in Secret Manager, and deploys one always-on Cloud Run instance ([ADR 0007](docs/adr/0007-secret-manager-single-instance.md)).

## Repo map
```
api/app/contracts/   shared Pydantic models (source of truth for OpenAPI and web types)
api/app/db/          ClickHouse schema + client
api/app/loader/      data pack -> events, facts, hierarchy
api/app/rules/       R1-R5, R8 and E9 as SQL + runner
api/app/engine/      case engine, card matcher, replay clock, store, masking
api/app/agent/       guest agent, copilot, learning loop
api/app/extract/     Gemini client + extraction schemas + recorded responses
api/app/integrations/ Gradium, Vonage, Tavily
api/app/auth/        password + Verify 2FA, sessions, rate limit
api/app/routers/     one file per endpoint group
api/playbooks/       playbook cards (YAML), drafts/ need approval
web/                 Next.js: radar, case, replay, knowledge, live, guest (/g), ops metrics, login
docs/                architecture, ADRs, API, security, judging, partner tech
```

## Docs
- [docs/architecture.md](docs/architecture.md) — diagrams and why
- [docs/adr/](docs/adr/) — decisions
- [docs/judging.md](docs/judging.md) — each criterion mapped to evidence
- [docs/api.md](docs/api.md) · [docs/security.md](docs/security.md) · [docs/partner-tech.md](docs/partner-tech.md)
- [docs/IMPLEMENTATION.md](docs/IMPLEMENTATION.md) — scope and demo plan · [docs/TASKS.md](docs/TASKS.md) — task ids

## License
MIT, see [LICENSE](LICENSE). Data: Arbio's invented data pack; all names, codes and contacts are made up.
