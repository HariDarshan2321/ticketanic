# Engine hand-over

State on Sat 28 Nov 2026, late evening. Area: Engine (E1–E12), owner Hüseyin.
Read `CLAUDE.md` and `docs/TASKS.md` first.

## Branches and PRs

| Branch | State | Contents |
|---|---|---|
| `engine/s02-radar` | **PR #2 open** and green before the merge from main. Auto-fix is on. **Not merged:** Hüseyin must approve | E1 loader, E2 hierarchy, E3 situations, E4 replay clock, E5 R1 + R2, the S02 part of E6/E7/E11 (radar, case, sources), masking. Main merged in with `8a1cfa9` (Makefile conflict resolved) |
| `engine/e7-s02-loop` | pushed, no PR | dispatch / escalate / close; WhatsApp "1" → accepted (person becomes owner), "2" → escalated; voice note → steps done → closed as prevented; E8 escalation timer |
| `engine/e9-unread-chats` | pushed, no PR | E9: unread chats become above-water cases, thank-yous skipped (13 of 14) |
| `engine/e10-live-input` | pushed, no PR | E10: POST /input (device value, guest message, booking, note) |
| `engine/r3-email-facts` | pushed, no PR | R3: email facts (A3) pinned to a building; outage case with the affected stays |
| `engine/r4-bot-claims` | pushed, no PR | R4: auto-reply promised an amenity that is broken. Also the fix commit for the E7–E10 review |
| `engine/e7-replan-split` | pushed, no PR (this branch) | E7 re-plan/split: a delayed fix splits the stay case into guest / flat / next-guest cases |
| `engine/ci-clickhouse` | local branch, **not pushed** | CI ClickHouse service and pinned data pack. Pushing needs a token with the `workflow` scope (`gh auth refresh -s workflow`). Without it, engine tests skip in CI |

The stack is linear: each branch sits on the one above it. Its base is `main` from before PR #5 (feat/gemini-4); the stacked branches were rebased onto `main` after agent PR #1. To land the stack:
1. Merge PR #2 (needs Hüseyin's OK).
2. Rebase `engine/e7-s02-loop` and the branches above it onto the new `main`. Expect the same Makefile conflict as PR #2 (keep both the `demo` and `deploy-api` targets).
3. Open one PR per branch, in order.

The commits of PR #2 also appear, rebased, at the bottom of the stack; they drop out when you rebase onto a `main` that contains PR #2.

## Done (shown on data-pack data)
- **E1** loader: events, facts, kb_revisions, messages, global seq; counts match `_meta.json`.
- **E2** hierarchy: unit → building → property → city; reservations and locks hang under their unit.
- **E3** situations: S01 has 7 events, 4 of them conditional.
- **E4** clock: every read is "as of t"; jumping back deletes nothing; play mode.
- **E5** rules: R1 battery vs arrival, R2 source conflict, R3 email outage, R4 bot claim. Plus the E9 rule (unread chats).
- **E6** (first part): card match by `trigger_rule` + `match`, using the YAML cards only.
- **E7:** open, assign (the picked person stays suggested until accepted), prioritise (SLA), evidence, close; dispatch, accept, step done, voice note; re-plan/split.
- **E8:** escalation at `escalate_at` to the card's `escalate_when.to` team and a manager in the team; manual escalate.
- **E9** and **E10** as above.
- **E11** (first part): `/radar`, `/cases/{id}`, `/sources/{file}/{id}`; codes masked everywhere.

Checked live on 28 Nov:
- **Radar at 10:00:** 13 above, 4 below.
- **S02 loop:** dispatch, "1" through `/webhooks/vonage/inbound`, voice note, then prevented.
- **S01:** after the 16:45 note fires, the case splits into 3 children.

## Remaining, in priority order
1. **Learning loop (S09 demo beat, from the coordinator).** When R2/R3/R4 hit a knowledge entry, build an `app.agent.learn.StaleHit` and call `draft_kb_fix(hit, store)`.
   - Today nothing calls it, so `GET /kb` stays empty.
   - For R2 the KB evidence row has `source_file=knowledge.json` and `source_id=<kne id>`. The newer fact is the other source's (units.json, a job, an email).
   - Call it through `app/engine/extraction.py` (sync wrapper, fresh client, 5 s budget). Write a `case_events` evidence row pointing at the fix.
   - Mention in the PR that the engine calls an agent function.
   - Approval writes a new KB revision. It should also write a fact with `source_file=knowledge.json` and `source_id=<kne id>`, so R2 clears.
2. Land the stack as above, and push `engine/ci-clickhouse`.
3. **E11 roles:** door codes are masked always; there is no unmask for leads yet.
4. **R8** open loop (repeat fault, next guest into an open problem, promise past due) and **R6** schedule clash (agreed checkout vs cleaning; code expiry).
5. **E12 metrics:** signal_at, owner_at, fixed_at, guest_told_at; "in this replay" counters.
6. **R5** calendar overlap, **R7** next-guest needs, **A11** card learning on close with no card (close route TODO).
7. `make demo` loads the data pack only; restart the API to reset the clock.

## Known issues and open findings
- **R1:** names the night-cover person without checking weekday or city.
- **Workers:** one API worker only (`seq` is per process); the clock is a per-process singleton.
- **`USE_FIXTURES`:** global, not per area.
- **Extractors:** only the heating email has a recording. The door-code email (S05) needs live Gemini for R3. Voice notes and thank-yous fall back to keywords without Gemini.
- **WhatsApp replies:** `LAST_TASK` in the agent code ties a bare "1" to the latest task sent to that number. Unsigned webhooks are accepted in mock mode, so in mock mode anyone can post a reply.
- **Replay:** events are not marked "prevented" (the split screen can use case status).
- **Not yet reviewed:** R3, R4 and the split had no reviewer pass. E1–E5 and E7–E10 were reviewed and their findings fixed.
- **Rosetta:** the local ClickHouse build used here (Intel build under Rosetta) has no simdjson; E9/R4 SQL set `allow_simdjson = 0`.
- **`.env`:** don't set `GEMINI_MODEL`, because `gemini-2.5-flash` returns 404 for new keys. Never commit `.env`.

## Run the tests
```bash
make fetch-data                                   # data pack -> data/arbio (gitignored)
clickhouse server -- --http_port=8123 --path=/tmp/ch/   # any local ClickHouse; tests use throwaway DBs
cd api && uv sync --frozen && uv run pytest -q    # TEST_CLICKHOUSE_URL defaults to http://localhost:8123
uv run ruff check . && uv run ruff format --check .
```
Without ClickHouse or the data pack, the engine tests skip; `REQUIRE_TEST_DEPS=1` makes them fail instead. 267 tests pass locally on `engine/e7-replan-split`.

## Run the engine
```bash
# .env: CLICKHOUSE_HOST=localhost CLICKHOUSE_PORT=8123 CLICKHOUSE_SECURE=false
#       DISPATCH_PHONES="Sophie Wendt=+49...;Marek Nowak=+49..."   (allow-listed demo phones)
make demo                                          # loads the data pack
cd api && USE_FIXTURES=false uv run uvicorn app.main:app --port 8000
```
