# Judging evidence

Each criterion maps to a file, a test, a live URL or a number. **Live** = deployed and tested. **Built** = in `main` and tested, not on the live path. **Planned** = not in `main`.

Tests: CI runs the full API suite with ClickHouse and the data pack on every PR (`.github/workflows/ci.yml`); locally the engine tests skip without them.
Live API: https://ticketanic-api-955645405543.europe-west1.run.app/docs (real mode, `/health`).

## Arbio track
| Criterion | Evidence | Status |
|---|---|---|
| Solve simple problems with nobody involved | Guest agent answers from the stay's cases and approved KB: `api/app/agent/guest.py`; `POST /chat/{reservation_id}`; tests `api/tests/agent/test_guest.py`, `test_chat.py` | Live |
| Help the person who takes over | Tic, the ops assistant (`/assistant`): ask about cases, dispatch, escalate, note, close, and message every guest in a building, each write after a confirm: `api/app/agent/ops.py`, `ops_tools.py`; tests `test_ops*.py`, `test_ops_broadcast.py`. Live-call assist tips: `api/app/agent/copilot.py` (voice UI hidden for judging) | Live |
| Right scope, one owner, changes on new facts | R1–R5, R8 and E9 SQL → case with owner, priority, `due_at`, evidence; cases close when the rule stops firing: `api/app/engine/cases.py`; tests `api/tests/engine/test_cases.py`, `api/tests/rules/`; re-plan/split and dispatch in `api/app/engine/replan.py`, `actions.py` | Live |
| Rules that live in people's heads | Active and draft YAML playbook cards from HOW_WE_WORK: `api/playbooks/`; `api/tests/test_playbooks.py`. Each card sets steps with owner teams, escalation and the guest line | Live |
| Guest told only what they need | `guest_line` per card (null = not told); guardrails block codes, money, promises, unknown times: `check_sentence` in `guest.py` | Live |
| Learns from staff, not guests | Named approver required, `GuestClaimError` on guest evidence: `api/app/agent/learn.py`; `test_learn.py`, `test_kb_live.py` | Live (in-memory store) |
| Would we use it on Monday | No situation ids in non-test code; loader reads any pack in the same shape (`api/app/loader/`); any channel posts to `POST /channels/inbound`; WhatsApp to field staff; verified close (`POST /cases/{id}/verify`); `make setup && make dev` with no keys | Live |

## Technical depth
| Claim | Evidence |
|---|---|
| Point-in-time state | `argMax(value, (ts, seq))` in `FACTS_AT_SQL` (`api/app/db/client.py`) and in each rule SQL |
| Replay without deletes | `api/app/engine/clock.py`; `api/tests/engine/test_clock.py` |
| Streaming voice | Gradium STT turn detection + sentence TTS + barge-in: `api/app/integrations/gradium.py`; `api/tests/integrations/test_gradium_wire.py` |
| Live latency | Hydrogen first token 2.5 s vs Neon 5.1 s (commit `138c7ae`); `latency_ms` on the first `agent_text` / `agent_audio` |
| Typed end to end | Pydantic → `docs/openapi.json` → `web/src/lib/api-types.ts`; drift test `api/tests/test_stubs.py` and CI diff check |
| Code masking | `api/app/engine/mask.py`; `api/tests/engine/test_mask.py` |

## Partner side challenges
| Partner | Evidence | Status |
|---|---|---|
| Gemini | Interactions API, structured output, streaming, fallback model, recorded replay: `api/app/extract/gemini.py`; golden tests `api/tests/extract/` | Live |
| Gradium | `/voice/token`, `/live`, voice-note STT: `api/app/integrations/gradium.py`, `stt.py` | Live (mock without key) |
| Vonage | WhatsApp dispatch and replies (tested on prod with a real phone), verified inbound webhooks, Verify v2 SMS login: `api/app/integrations/vonage.py`, `api/app/auth/verify.py`; `test_vonage.py`, `test_auth.py`; `make smoke` checks unsigned inbound → 401 | Live |
| Tavily | `api/app/integrations/tavily.py`; copilot calls it via `lookups.hotel_tip` (`api/app/agent/lookups.py`); `test_tavily.py` | Built |
| ClickHouse | Only store, 6 append-only tables, rules as SQL | Live |
| Aikido | 5 findings, 4 fixed, 1 waits for the 14-day rule: [aikido-report.md](aikido-report.md) | Done |

## Quality signals
| Signal | Where |
|---|---|
| CI: ruff, pytest, eslint, tsc, next build, type drift | `.github/workflows/ci.yml` |
| Security: gitleaks, pip-audit, pnpm audit, Aikido gate | `.github/workflows/security.yml`, [security.md](security.md) |
| Evals | `make eval`, in CI: 42/42 pass, 0 code leaks, p50 1.5 s ([evals/results.md](evals/results.md)) |
| Decisions | [adr/](adr/) |

## Submission checklist
| Requirement | Where |
|---|---|
| Public repo, setup | [README.md](../README.md) |
| API and tools docs | [api.md](api.md), [partner-tech.md](partner-tech.md) |
| Technical docs | [architecture.md](architecture.md), [adr/](adr/), [security.md](security.md) |
| 2-minute video | Link in the README "Demo video" section |
| Jury access | **Jury login** button on `/login` |
