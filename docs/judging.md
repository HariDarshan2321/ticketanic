# Judging evidence

Each criterion → the evidence in this repo. **Done** = in the code and tested now. **Planned** = assigned to a task id in [TASKS.md](TASKS.md), not in the code yet. This file is updated as tasks land; a claim moves to Done only with a file and a test.

## Arbio track
| Criterion | Evidence | Status |
|---|---|---|
| Solve simple problems with nobody involved | Guest agent Auto mode answers from the live case (`api/app/agent/guest.py`, A7); prevention cases close as `prevented` before the guest notices (`close_as` in cards) | Planned |
| Help the person who takes over | Assist tips over `/live/{reservation_id}` (`api/app/routers/live.py` stub streams `LiveTip`s; real copilot A8); staff screen `web/src/components/StaffConsole.tsx` | Contract + stub done; copilot planned |
| Tickets with the right scope, one owner, that change when something new happens | `Case` model with `scope`, `parent_id`, `child_ids`, `owner`, `due_at`, `escalate_at` (`api/app/contracts/cases.py`); all changes are `case_events` (`api/app/db/schema.sql`); case engine E7, escalation E8 | Contracts done; engine planned |
| Playbook / rule set that lives in people's heads | Readable YAML cards validated by `Card` (`api/playbooks/`, `api/tests/test_contracts.py::test_playbook_cards_validate`); approval flow `/cards/{id}/approve`; card learning A11 | Schema + 1 card done; more cards A9 |
| Guest told only what they need | Separate `guest_line` per case; `null` means guest not told | Contract done |
| Learns from staff, not guests | KB fixes need a named approver (`KBFix`, `/kb/{id}/approve`); guest words stored as `guest_msg` events | Contract + stub done; learning A10 |
| Looks and feels good | Six screens: `web/src/app/{radar,cases/[id],replay,knowledge,live,login}` | Skeleton done; polish W1-W10 |
| Would we use it on Monday | Runs on the data pack's own shapes and ids; `docker compose up`; live input `/input`; no situation ids in code (reviewer + CLAUDE.md rule) | Skeleton done; E10 planned |

## Stage 1
| Criterion | Evidence | Status |
|---|---|---|
| Creativity | Predicts problems below the water line by joining facts across sources at time T; replay split screen "today vs Ticketanic"; one live stream with Auto and Assist modes | Design in [architecture.md](architecture.md); build planned |
| Technical complexity | Event-sourced store in ClickHouse with point-in-time facts (`FACTS_AT_SQL` in `api/app/db/client.py`); SQL rules; streaming STT → LLM → TTS with context prefetch on partial transcripts; typed contract end to end (Pydantic → OpenAPI → TypeScript, drift tests in `api/tests/test_stubs.py` and CI) | Typed pipeline done; engine and live call planned |
| Partner-tech bonus | Six partners in the core path, see [partner-tech.md](partner-tech.md) | ClickHouse schema + Aikido CI done; others planned |

## Partner side challenges
| Partner | What we show | Status |
|---|---|---|
| Gemini | Structured-output extraction, guest agent with tools, copilot, drafts of KB fixes and cards | Planned (A1, A3, A7, A8, A10, A11) |
| ClickHouse | Only store; event log + `argMax` point-in-time state; rules as SQL; replay any moment | Schema + client done; loader/rules planned (E1, E5) |
| Gradium | Streaming voice for the live guest call and field voice notes | Planned (A2) |
| Vonage | WhatsApp field loop with "1" replies and voice notes; Verify v2 2FA ("identity beyond a password") | Routes stubbed; planned (A4, A5) |
| Tavily | Candidate hotels and outage checks as evidence with URL | Planned (A6) |
| Aikido | PR gating via the Aikido PR Checks app, release gate job, report in `docs/aikido-report.md` | CI job done; app install + report pending (A12) |

## Submission checklist
| Requirement | Where |
|---|---|
| Public repo, full source | this repo |
| README with setup | [README.md](../README.md) |
| Docs of APIs, frameworks, tools | [api.md](api.md), [partner-tech.md](partner-tech.md) |
| Technical docs | [architecture.md](architecture.md), [security.md](security.md) |
| 2-minute video | planned |
