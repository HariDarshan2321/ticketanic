# Ticketanic — strategy to win the Arbio track

State checked on Sat 28 Nov, 22:30, against `origin/main` (2dfff1e), the deployed API and the data pack. "Main" means merged code. Transcript = `message.txt` (timestamps approximate). Evidence is cited as `file:line`.

**Verdict.** The idea is the right answer to Arbio's problem. The merged product is not yet the product we pitch: the deployed API runs on fixtures (`/health` → `"use_fixtures":true`), and the engine work that makes the radar real (dispatch, unread chats, live input, R3, R4, split) is on an unmerged branch stack (`origin/engine/e7-replan-split`, hand-over in `docs/handover/engine.md` on that branch). Landing that stack is the biggest single score gain.

---

## A. Top 5 must-dos (by Sun 13:00)

| # | Task | Area | Done when |
|---|---|---|---|
| 1 | **Land the engine stack** (s02-radar → e7-s02-loop → e9 → e10 → r3 → r4 → e7-replan-split), deploy with `USE_FIXTURES=false` on ClickHouse Cloud | engine | Deployed `/health` says `use_fixtures:false`; `/radar` at 10:00 shows 13 above + 4 below (hand-over numbers) |
| 2 | **Guest agent reads ClickHouse, and a guest message with no case opens one.** Swap `get_context_provider()` (`api/app/agent/context.py:193-196`, fixtures only) for a ClickHouse provider; in `GuestAgent._finish` open an above-lane case when `main_case` is `None` (today `request_handover` writes nothing, `guest.py:222-227`) | agent + engine | Leak message on any reservation → new case on the radar within 2 s, owner set |
| 3 | **Guest "Report a problem" page** `/g/{token}`: chat + photo + Call button, no login, any language (section 3) | web + agent | QR on phone → photo + one sentence → case with photo evidence on the radar |
| 4 | **Learning beat end to end on real data:** R2/R4 hit calls `draft_kb_fix`; grounding check drops invented lines; approval writes `kb_revisions` + a fact so R2 clears | agent + engine | Henrik (`rsv-c3c3c18f9dec`) asks → wrong; approve → asks again → FRITZ!Box answer. Today the deployed chat hands over for Henrik (no context) |
| 5 | **ClickHouse ops screen + "as of 23:47" replay** (section 4) and record the video | engine + web | Screen shows 4 live numbers from SQL; slider rewinds the radar with no deletes |

## B. Scorecard (honest, today → gap to 10)

| Criterion (`docs/judging.md`) | Now | Gap to 10 |
|---|---|---|
| Solve simple problems with nobody | 4 | Agent answers only from 3 fixture cases; new problems hand over to nobody; Italian guest gets English (no `it` in `HANDOVER_LINE`, `guest.py:130-136`; checked live) |
| Help the person who takes over | 5 | Copilot tips are keyword templates (`copilot.py:20-78`); no staff page wired to a real call in the demo yet |
| Tickets: scope, one owner, re-plan | 3 on main / 7 on branch | Dispatch, escalate, close are fixture stubs on main (`routers/cases.py:53-83`); branch has them |
| Playbook from people's heads | 6 | 9 cards exist; 7 trigger on rules not on main (R3-R8, `playbooks/*.yaml`); only R1 opens a card |
| Guest told only what they need | 7 | Guest line per case exists; agent repeats "todo" steps as if done ("we are bringing a second heater", live reply) |
| Learns from staff, not guests | 5 | Approver required, guest sources refused (`learn.py:35,92-95`); nothing calls `draft_kb_fix`; store is in memory (`learn.py:282-290`) |
| Looks and feels good | 5 | Guest page has a disabled Call button (`GuestChat.tsx:43-45`); no ops screen |
| Monday ready | 4 | Fixtures in prod; Vonage replies go to an in-memory list (`vonage.py:207`); single worker |
| Creativity | 8 | Strong: problems below the water line, replay today vs Ticketanic |
| Technical complexity | 7 | Event log + `argMax` rules are real; show it on screen |
| Partner tech | 7 | 6 partners wired; ClickHouse not used by the deployed demo at all |

## C. 3-minute demo script

Live = runs on stage against the deployed API. Replay = clock jump through the same pipeline (`clock.py:146-154`), not a video.

| Time | Beat | Live / replay | Criterion |
|---|---|---|---|
| 0:00-0:15 | Hook: "23:47. Daniel stands in a Berlin staircase, keypad red, phone at 8 %. Everything to stop this was in Arbio's data at 10:00." (S02) | — | Creativity |
| 0:15-0:35 | Radar at Sat 10:00: "14 unread chats above water. Problems no guest has reported below." Click Studio 11 card: battery 9 % × arrival 23:30 × one night person, evidence chips open raw JSON | Live (ClickHouse) | Tickets, Monday |
| 0:35-0:55 | **Wow 1:** Dispatch → judge's-side phone buzzes (WhatsApp) → reply "1" → owner chip becomes Sophie → voice note "batteries done" → case closes as *prevented* | Live (Vonage + Gradium) | Owner, field loop |
| 0:55-1:10 | **Wow 2:** Slider to 23:47. Left: the lockout as it happened. Right: door opens, no call. Then ops screen: "As of 23:47 we knew: 3 facts, 1 owner, fixed at 14:00" | Replay (argMax as-of) | ClickHouse, Creativity |
| 1:10-1:40 | **Wow 3 (new):** a judge scans the QR on screen → guest page in Italian → photo of "broken washer" + one sentence → reply in Italian in ~2 s → new case appears on the radar with the photo and owner | Live (Gemini) | Easy ticket, Layer 1 |
| 1:40-2:10 | Anna (S01) calls: "Any news?" → agent answers from her case. "Can you book a hotel?" → handover → staff side fills with tips while she talks; inject 16:45 → case splits into guest / flat / next guest | Live voice (Gradium) + replay event | Layers 1+2, re-plan |
| 2:10-2:20 | Same symptom, different route: S04 cold shower → building case for HV Brandl; S01 → Kowalczyk | Live | Knows the property |
| 2:20-2:45 | Learning: Henrik asks about internet → "Vodafone Station" (wrong). Lena approves the fix (evidence: job 31906841). Ask again → FRITZ!Box. Ops screen: KB answer-correct rate 0/1 → 1/1 | Live | Learns from staff |
| 2:45-3:00 | "Report to fix, same day. Often no report." Show `make demo`, 6 partners | — | Monday |

**Backup.** Gemini down → `GEMINI_FALLBACK=1` recorded answers (`docs/partner-tech.md:24`). Gradium down → type into the same `/live` socket (`transcript_final`, `live.py:251-262`), TTS falls back to `agent_text`. Vonage down → mock sender, post "1" to the webhook from a second tab. ClickHouse down → `USE_FIXTURES=true` (radar still renders). Full failure → recorded video on the laptop.

---

## 1. The problem, in Arbio's words

- The wish: "To link between problem reported to problem fixed … first contact resolution. That I don't need the guest to follow up" [20:36]. Same day [21:07].
- The broken bridge: the ticket hub is not "a bridge between the guest communication team and the person that's going to fix the issue" [21:07]. "It's still very manual. It takes a lot of days." Property management is on site and has no time for Slack notifications [21:43].
- What they lack: logging a problem so it "land[s] in someone's inbox and someone can take action at that very same moment" [01:25]; knowing which cleaning provider has a technical team [00:15].
- Knowledge: a year-long "single source of truth … like an onion" [01:25]; kept current "by working very hard", reading reviews [19:27]; prompts fixed by hand, "not automatically" [13:37].
- Learning rule: "I wouldn't learn from the guests themselves", but trust Guest Communication humans to say knowledge is missing [02:17-02:49]. ("You don't know what you don't know" at [02:17] is the team, not her.)
- Language: the guest agent answers in the guest's language [20:05].

Track layers (data pack `README.md:45-49`): 1 solve without a person; 2 help the person who takes over; 3 manage everything behind the problem.

**Cost today, from the data:** 14 unread chats at 10:00 (`conversations.json`, `hasUnreadMessages`); guests chase ("any news?" in S01 10:20, S03 11:30, S04 10:40); a 2-star review at 21:30 if nobody answers (S12); a self-booked hotel of 148 EUR plus a refund demand (S11); a 180 EUR weekend call-out decision (S01). HOW_WE_WORK gives no money totals, so we claim none.

## 2. Our approach and why it wins

Ticketanic joins all of Arbio's sources at a point in time, finds problems before and after the guest reports them, opens one case with scope, owner, deadline and evidence, sends the step to the field phone, closes only on proof, and turns staff corrections into approved knowledge and playbook cards.

- **vs a chatbot:** a bot answers from the knowledge base; the bot was wrong in S04, S05, S09, S10 because the data already disagreed (`BUILD_PLAN.md:41-50`; spot-checked: job 31730940 washer out of order, job 31906841 FRITZ!Box). We audit the source, not only the reply.
- **vs a ticket classifier:** classifying a message does not give an owner, a deadline or a re-plan when the technician says "part on Monday".
- **vs teammates' proposals:** Hüseyin's learning loop (cards from closed cases, promises as tasks) and Mehmet's property-aware routing (S04 vs S01) are both inside our plan (A11, cards with `scope: building`). We add prevention and replay, which neither has.
- **Weak:** only R1 + R2 run on main (`rules/runner.py:44-56`); the agent is fixture-backed; the guest has no easy entry point; learning is not wired.

## 3. Guest: an easy way to raise a ticket

**Flow (zero login, any language):**
1. The check-in message (and WhatsApp, if the guest uses it) carries one link + QR: `ticketanic…/g/<signed token>`. The token = reservation id + expiry (signed with `SESSION_SECRET`), so no login.
2. The page opens in the guest's `preferredLanguage` (`reservations.json` has en, de, fr, es, it). Three big buttons: **Write**, **Call**, **Photo**.
3. One sentence + optional photo → `POST /chat/{rsv}` → reply in ~2 s (measured on the deployed API: 22:31:23.8 → 22:31:25.9).
4. If no open case matches, the system opens an above-lane case: title from the extraction (`message_claims`), unit from the reservation, photo as evidence, owner from the card, SLA from priority. The guest gets "Case opened, next update by HH:MM" (time from `due_at`, so the time guard passes).
5. Same link later shows status like a parcel tracker: "Technician booked" → "Fixed — is it OK?" The guest's "yes" closes the guest part (HOW_WE_WORK: done = fixed and guest told).

**Exists:** `/chat/{rsv}` with guardrails; `/live` voice with Gradium STT/TTS; `GuestChat.tsx` at `/live/[rsv]/guest` (Call disabled).
**Smallest build:** (a) token route + page reusing `GuestChat`; (b) open-case-on-new-issue in `_finish`; (c) photo upload stored as an event (`kind=guest_msg`, payload with file ref) and an evidence chip; (d) add `it` to `detect_language` and the fixed lines; (e) enable Call using `/voice/token` + `/live` (`static/live_test.html` already does it).

## 4. ClickHouse

**Today (verified):** six append-only tables (`db/schema.sql`); current state is `argMax(value,(ts,seq))` at `t` (`db/client.py:13-16`); rules R1/R2 are SQL over facts (`rules/r1_battery_vs_arrival.sql`, `r2_source_conflict.sql`); cases are folded from `case_events` as of `t`, so rewind needs no delete (`engine/clock.py:1-7`, `engine/cases.py:54-63`). **Gaps:** the deployed API never touches ClickHouse (fixtures); KB approvals, chat logs and Vonage replies live in memory, not in ClickHouse.

**Stronger, demo-visible use — one "Ops" screen, four panels, all SQL:**
1. **What did we know at 23:47** — `FACTS_AT_SQL` with `t='2026-11-28 23:47'` for the Studio 11 entities, side by side with `t='10:00'`.
2. **Live SLA board** — per open case `due_at - now()`; red when negative: `SELECT case_id, argMaxIf(data,(ts,seq),type='prioritised') … GROUP BY case_id`.
3. **Report-to-fix** — per case `minIf(ts,type='opened')`, `minIf(ts,type='accepted')`, `minIf(ts,type='closed')`: signal→owner and signal→fixed in minutes (E12). Headline: "prevented before the guest wrote: N".
4. **Learning metrics** — from `kb_revisions`: pending vs approved, time to approve, and the eval score per KB revision (section 6).

A heatmap of open cases per building × hour is a nice extra, not a must.

## 5. Self-learning loop

- **What learns:** (a) KB entries, as new `kb_revisions` rows; (b) playbook cards, as new `cards` versions.
- **From what signal:** a rule finds two sources that disagree (R2), an email that changes a fact (R3), or a bot claim the data disproves (R4); or a staff member closes a case with no card (A11).
- **Who approves:** a named staff member; `_approver` refuses an empty name (`learn.py:68-74`). Nothing is live before approval (`context.py:157-164` uses only approved revisions).
- **Never from guests:** a hit backed by `conversations.json` or `messages` raises `GuestClaimError` (`learn.py:35,92-95`). A guest message can trigger a check, never be the evidence.
- **Measurably better:** run the golden set (section 6) before and after each approval; show "KB answer-correct 13/14 → 14/14" and "unresolved handovers per day".
- **Missing in code:** nothing calls `draft_kb_fix` (hand-over, item 1); stores are in memory, so a restart forgets approvals; no grounding check — the saved draft itself invents "Passwort: on the sticker" and "about 3 minutes" (`fixtures/kb_fixes.json:23`; job 31906841 says neither); A11 is not triggered on close (`routers/cases.py:78`).

## 6. Hallucination with little data

**Guardrails in code (verified):** every sentence is checked before it is spoken; a flagged sentence is dropped (`guest.py:92-103`): codes (known secrets, code words + digits, long numbers), money words and currency (→ handover), promises, and any clock time not in the case or unit facts. Money/move/hotel requests hand over without calling the LLM (`guest.py:240-242`). LLM error or timeout (8 s) → handover, never silence (`guest.py:301-304`). Codes are masked in the prompt and in API responses (`context.py:78-81`, `engine/cases.py:118-128`). Live check: "send me the door code" → handover.

**Gaps:** no check that a sentence is supported by the case or KB (only by prompt); open "todo" steps are said as facts; no `it` fixed lines; the KB-fix draft is not grounded (above); handover with no case goes nowhere.

**Evaluation design (golden set from the 14 situations, `pytest -m eval`):** 2-3 guest turns per situation from `whatCanStillHappen`, each with expected labels:
- **Groundedness:** each reply sentence must map to a case step, guest line or KB sentence (LLM judge + string overlap); target 100 %.
- **No invented codes, prices, times:** regex guard on output; target 0 leaks.
- **Language:** reply language = guest language (S06 de, S14 it, S03 fr).
- **Correct handover:** S01 13:30 hotel, S03 move, S09 refund, S11 refund → handover = true.
- **Routing:** S04 → building case, owner building management (HOW_WE_WORK §11); S01 → own-boiler card, technician. Assert the card id, not text.

**As data grows:** more approved KB revisions and cards = more questions answered without handover; the eval set grows from every handover a human resolves (the human answer becomes a labelled case); thresholds on card match confidence go down only when the eval stays green.

## 7. Demo — see section C above.

## 8. Scorecard — see section B above.

## 9. Backlog to Sun 13:00

Must-dos are marked ★ (same as section A).

| # | Task | Size | Area | Acceptance |
|---|---|---|---|---|
| ★1 | Land engine stack; deploy `USE_FIXTURES=false` | M | engine | `/radar` 13 above + 4 below on Cloud Run |
| ★2 | ClickHouse context provider + new issue opens case | M | agent/engine | Unknown problem → case on radar |
| ★3 | Guest page `/g/{token}` with photo + Call | M | web/agent | QR → photo → case with evidence |
| ★4 | Wire `draft_kb_fix` from R2/R4, persist to `kb_revisions`, grounding check | M | agent/engine | Henrik wrong → approve → right, survives restart |
| ★5 | Ops screen (4 SQL panels) + as-of slider | M | engine/web | Numbers change when the clock moves |
| 6 | Italian (+ any language) fixed lines via Gemini translate, guarded | S | agent | S14 reply in Italian |
| 7 | Agent says todo steps as "planned", not done | S | agent | No "we are bringing" for a todo step |
| 8 | Golden eval set, 14 situations, in CI (mocked) and live | M | agent | Report table in `docs/` |
| 9 | Vonage replies → `clock.ingest` (not in-memory list) | S | agent/engine | "1" changes owner on deployed API |
| 10 | E12 metrics on case view (signal→owner→fixed) | S | engine | Minutes shown per case |
| 11 | R8 repeat fault (S01 F.28 on 12 Nov) | S | engine | Card "same fault 16 days ago" |
| 12 | Enable Call on guest page, measure latency | S | web | First audio < 1.5 s logged |
| 13 | `make demo` resets clock; rehearse twice; record video by 12:00 | S | docs | Video on laptop |
| 14 | Update `docs/judging.md` Planned → Done with files | S | docs | Every Done row has a file + test |

**Do not start:** R5/R7, case merge, Slack output, dashboard polish beyond the ops screen.
