# Ticketanic — Detailed Implementation Plan (task level)

Read with `IMPLEMENTATION.md` (scope, demo, architecture). This file is the **build checklist**: shared contracts first, then tasks per area, then checkpoints.

Three areas, one owner each: **E = Engine**, **W = Web**, **A = AI + integrations**. Every task has a file path and a "done when". Tick boxes as you go.

Data pack: `~/Desktop/arbio-bbh-2026/data`. Snapshot: **Sat 28 Nov 2026 10:00 Europe/Berlin**.

---

## 0. Tonight, first hour (all three together)

- [x] **0.1 Repo.** Public GitHub repo `ticketanic`, first commit now (rule: created at the hackathon). Add `README.md` stub, `LICENSE` (MIT), `.gitignore`, `.env.example`.
- [ ] **0.2 Keys.** Put in `.env` (never commit): `CLICKHOUSE_HOST/USER/PASSWORD`, `GEMINI_API_KEY`, `GRADIUM_API_KEY`, `VONAGE_API_KEY/SECRET`, `VONAGE_APPLICATION_ID`, `VONAGE_PRIVATE_KEY_PATH`, `VONAGE_WHATSAPP_SANDBOX_NUMBER`, `TAVILY_API_KEY`, `SESSION_SECRET`. Credit codes are on the hackathon Partners page.
- [ ] **0.3 ClickHouse Cloud.** Create the service; **turn off auto-idling**.
- [ ] **0.4 Public URL for webhooks.** A tunnel (for example cloudflared) or a small cloud deploy of the API. Vonage must reach `/webhooks/vonage/*`.
- [ ] **0.5 Vonage sandbox.** Allow-list all 3 team phones for WhatsApp (send the join message from each phone). Register up to 4 test numbers for Verify SMS. Note: 100 sandbox messages/month, 24 h window, no templates → **mock the sender during development**.
- [ ] **0.6 Mentor (30 min).** Ask the 4 open questions (`IMPLEMENTATION.md` §11). Write 6–8 playbook cards with them (task A9).
- [x] **0.7 Skeleton.** `docker-compose.yml` with `api` (FastAPI, port 8000) and `web` (Next.js, port 3000). Both start with `docker compose up`.

Done when: everyone can run the empty app, ClickHouse answers `SELECT 1`, a test WhatsApp reaches a phone.

---

## 1. Shared contracts (agree before splitting up)

### 1.1 Event kinds (`events.kind`)
`booking`, `guest_msg`, `bot_msg`, `staff_msg`, `email`, `job`, `device`, `call`, `field_reply`, `field_voice`, `staff_input`, `kb_change`, `card_change`.

Every event: `ts` (DateTime64 Europe/Berlin), `seq` (UInt64, global counter), `kind`, `entity_ids` (Array(String): rsv-/unt-/bld-/prp-/cty-/sml- ids), `payload` (JSON string), `source_file`, `source_id`, `actor`.

### 1.2 ClickHouse DDL (`api/app/db/schema.sql`)
```sql
CREATE TABLE events (
  ts DateTime64(3,'Europe/Berlin'), seq UInt64, kind LowCardinality(String),
  entity_ids Array(String), payload String, source_file String, source_id String, actor String
) ENGINE = MergeTree ORDER BY (ts, seq);

CREATE TABLE facts (
  entity_type LowCardinality(String), entity_id String, attribute String, value String,
  ts DateTime64(3,'Europe/Berlin'), seq UInt64, source_file String, source_id String, confidence Float32
) ENGINE = MergeTree ORDER BY (entity_id, attribute, ts, seq);

CREATE TABLE case_events (
  case_id String, ts DateTime64(3,'Europe/Berlin'), seq UInt64, type LowCardinality(String),
  data String, actor String
) ENGINE = MergeTree ORDER BY (case_id, ts, seq);

CREATE TABLE cards (card_id String, version UInt32, yaml String, status LowCardinality(String),
  approved_by String, ts DateTime64(3,'Europe/Berlin'), seq UInt64) ENGINE = MergeTree ORDER BY (card_id, version);

CREATE TABLE kb_revisions (entry_id String, revision UInt32, title String, body String, links Array(String),
  status LowCardinality(String), approved_by String, evidence Array(String), ts DateTime64(3,'Europe/Berlin'), seq UInt64)
  ENGINE = MergeTree ORDER BY (entry_id, revision);

CREATE TABLE messages (conversation_id String, reservation_id String, ts DateTime64(3,'Europe/Berlin'), seq UInt64,
  sender LowCardinality(String), channel LowCardinality(String), text String) ENGINE = MergeTree ORDER BY (conversation_id, ts, seq);
```
**Current value of a fact at time T:**
```sql
SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value
FROM facts WHERE ts <= {T:DateTime64(3)} GROUP BY entity_id, attribute
```
(`(ts, seq)` tie-breaker keeps the result stable when two rows share a timestamp.)

### 1.3 Case model (derived from `case_events`)
```json
{
  "case_id": "c-…", "title": "23:47 tonight: Daniel locked out of Studio 11",
  "lane": "below|above", "scope": "reservation|unit|building", "scope_ids": ["rsv-198d6c3f0eda"],
  "parent_id": null, "priority": "urgent|high|medium|low", "due_at": "…",
  "owner": {"team": "property_management_de", "person": "Sophie Wendt"},
  "card_id": "lock_battery_before_arrival", "next_step": "…",
  "steps": [{"id": "s1", "text": "…", "owner": "…", "state": "todo|sent|accepted|done"}],
  "guest_line": "…", "escalate_at": "…", "evidence": [{"label": "battery 9%", "source_file": "smart_locks.json", "source_id": "sml-a8eb8ee4c426"}],
  "status": "open|prevented|closed", "history": [ … case_events … ]
}
```
SLA from HOW_WE_WORK: urgent = now, high = 2 h, medium = same working day, low = 24 h.

Code: `api/app/contracts/cases.py` (`Case`, `CaseSummary`, `CaseEvent`). Added beyond the JSON above: `city`, `building_id`, `child_ids`. `case_events.type` is one of: `opened, scoped, assigned, prioritised, dispatched, accepted, step_done, replanned, split, evidence_added, guest_told, escalated, closed`.

### 1.4 Playbook card schema (`api/playbooks/*.yaml`)
```yaml
id: lock_battery_before_arrival
version: 1
trigger_rule: R1                  # which rule opens/updates it
match: {lock_provider: vendor_b}  # extra conditions
scope: reservation
owner_team: property_management_de
pick_person: on_call              # on_call | cleaner_on_site | named
priority: high
steps:
  - change 4xAA lock batteries before {deadline}
  - test backup keybox code and report which one works
guest_line: null                  # null = guest not told
escalate_when: {not_accepted_minutes: 120, to: property_management_lead}
update_guest_every_minutes: null
done_when: [field_confirmed, battery_normal]
close_as: prevented
source: "HOW_WE_WORK §6; kne-c0ef2ad3446e"
```

### 1.5 API endpoints (FastAPI, JSON)
| Method | Path | Owner | Purpose |
|---|---|---|---|
| POST | `/auth/login` | A | password → starts Vonage Verify, returns `request_id` |
| POST | `/auth/verify` | A | code → session cookie |
| GET | `/radar?t=` | E | cases open at time t, both lanes |
| GET | `/cases/{id}?t=` | E | full case incl. evidence + history |
| POST | `/cases/{id}/dispatch` | E→A | send current step to person (WhatsApp) |
| POST | `/cases/{id}/escalate` | E | manual "does not answer" |
| POST | `/cases/{id}/close` | E | close with reason |
| GET | `/sources/{file}/{id}` | E | raw JSON for an evidence chip |
| POST | `/input` | E | staff live input: guest message, device value, booking, note |
| GET/POST | `/replay` | E | get clock; `POST {t}` set; `POST {play:true}`; `POST {fire: event_id}` for "If" events |
| GET | `/kb?status=pending` | A | pending knowledge fixes |
| POST | `/kb/{id}/approve` | A | approve/edit/reject a fix |
| GET | `/cards?status=draft` | A | drafted cards |
| POST | `/cards/{id}/approve` | A | approve/edit/reject a card |
| POST | `/chat/{reservation_id}` | A | guest chat message → agent reply |
| GET | `/voice/token` | A | short-lived Gradium token for the browser |
| WS | `/live/{reservation_id}` | A | live call: transcript in, Auto replies / Assist tips out |
| POST | `/webhooks/vonage/inbound` | A | WhatsApp replies (text "1", voice note) |
| POST | `/webhooks/vonage/status` | A | delivery status |

Typed request/response bodies: `api/app/contracts/api.py`. `/radar` returns `{t, above[], below[]}`. Generated schema: `docs/openapi.json` (`make openapi`); a test fails if it drifts from the code.

---

## 2. Engine (E)

- [x] **E1 Loader** `api/app/loader/load.py`
  Read all JSON files; write one `events` row per record with its real timestamp (bookings `createdAt`/arrival, messages `date`, emails `receivedAt`, jobs `scheduledDate+scheduledTime` / `finishedAt`, lock devices `lastSeenAt`). Write `facts` for structured fields:
  - unit: `amenity:<name>` = status; `notes` = `operationalInfo.notes`; `max_occupancy`
  - lock: `battery` = `batteryLevel`, `provider`, `unit` (via `checkInSteps[].lock.smartLockResourceId`)
  - access code: `valid_from`, `valid_until` per reservation
  - reservation: `arrival`, `departure`, `check_in_time`, `guests` (`guest.composition.numberOfGuests`), `language`, `payment_state`, `state`, extras
  - building/property: `default_code`, `notes`
  - knowledge: seed `kb_revisions` revision 1 from `knowledge.json` (`latestRevision.bodyMarkdown`, `links`)
  - people: team, languages, city, raw `availability` text
  Done when: re-running gives the same row counts; `counts` match `_meta.json`.
- [x] **E2 Hierarchy** `api/app/loader/hierarchy.py` — map unit → building → property → city using `parent` = `pmsId` of the layer above. Helper `ancestors(entity_id)`. Done when: `unt-04d1cfc2733a` resolves to Lindenhof building, property and Berlin.
- [x] **E3 Situations → replay events** `api/app/replay/situations.py` — each `whatCanStillHappen` item becomes a pending event `{at, kind, by, text, refs}`. Items whose text starts with **"If "** are **conditional**: they fire only when the operator clicks Fire, or when a matching case action exists (for example a step "call Haustechnik Kowalczyk" marked done). Done when: S01 shows 7 events, 4 conditional.
- [x] **E4 Replay clock** `api/app/engine/clock.py` — `now()` returns replay time; `POST /replay {t}` jumps; play mode advances in steps; every new event runs the pipeline (E5 → E7). Same code path as live input. Done when: jumping from 10:00 to 23:59 fires S02 events in order.
- [ ] **E5 Rules** (partial: R1, R2, R3, R4 and the E9 rule in `api/app/rules/`; R5–R8 not yet) `api/app/rules/*.sql` + `api/app/rules/runner.py` — each rule is a parameterised SQL over `facts`/`events` at time T returning hits `{rule, scope, scope_ids, evidence[]}`. Build order R1, R2, R3, R4, R6, R8, then R5, R7.
  - **R1** vendor_b lock battery < 20 AND a reservation on that unit arrives today AND arrival time ≥ (night cover start − 1 h). Night cover from people (`guest_comm` night on-call).
  - **R2** same `attribute` for one entity (or KB text vs unit notes) with two different values → hit. Seed a small list of comparable attributes: backup code, router, door code, amenity status vs KB claim.
  - **R3** fact extracted from an email (A3) differs from KB/building fact for the same building.
  - **R4** a bot/agent message claim (A3 extraction) contradicts a fact (amenity status, KB rule).
  - **R6** agreed checkout time (extracted from staff message) > cleaning job time on that unit/day; access code `valid_until` < agreed stay end.
  - **R8** same fault on same unit within 30 days; next reservation arrives on a unit with an open case; promise with due date passed.
  - **R5** two non-cancelled paid reservations overlap on one unit; extension request vs next arrival.
  - **R7** next guest count/pets/items vs unit notes and cleaning job notes; unpaid fee extras.
  Done when: each rule has a pytest with a fixture from the data pack (`api/tests/rules/`), and **no situation id appears in code**.
- [x] **E6 Card matcher** `api/app/engine/cards.py` — load approved cards; map a rule hit to a card (`trigger_rule` + `match`). No card → case opens with `card_id=null` and goes to the copilot.
- [x] **E7 Case engine** `api/app/engine/cases.py` — on each hit or event: open, update, re-scope, split (parent/child), re-prioritise; compute `due_at` from SLA; pick person (`on_call` from people availability, `cleaner_on_site` from today's cleaning jobs). All writes are `case_events`. Done when: S01 16:45 event produces 3 child cases (guest / unit / next guest).
- [x] **E8 Escalation timer** `api/app/engine/escalation.py` — checks `escalate_at` against replay time; moves owner; writes `escalated`. Done when: "Sophie does not answer" moves owner after the card's minutes.
- [x] **E9 Unread chats → cases** — every conversation with `hasUnreadMessages=true` gets a case (above lane) unless it is a thank-you (A3 classifies). Done when: 13 cases from 14 unread chats.
- [x] **E10 Live input** `POST /input` — validates and writes an event, then runs the pipeline. Done when: setting Studio 11 battery to 60 removes the S02 card; adding an overlapping booking creates an R5 card.
- [ ] **E11 Radar + case API** (partial: routes and masking done; no role-based unmask yet) — `/radar`, `/cases/{id}`, `/sources/...`. Mask door codes in responses unless the user role allows.
- [ ] **E12 Metrics** — per case: signal_at, owner_at, fixed_at, guest_told_at; replay counters "messages avoided / calls avoided" (labelled "in this replay").

---

## 3. Web (W)

- [x] **W1 Shell + design tokens** `web/app/layout.tsx` — light/dark, one accent colour, type scale. Nav: Radar · Replay · Knowledge · Live call.
- [x] **W2 Login** `web/app/login` — password → code screen → session. Done when: wrong code is refused.
- [x] **W3 Radar** `web/app/radar` — clock at top; two lanes (above / below water); each card: title, scope icon, owner chip, priority, countdown to `due_at`. Filters: city, building. Polls `/radar?t=` every 2 s (or SSE).
- [x] **W4 Case view** `web/app/cases/[id]` — order: **next step** → owner chip → guest line → buttons (Dispatch, Escalate, Close) → evidence chips (click opens raw JSON drawer from `/sources`) → child cases → timeline of `case_events`. Done when: Dispatch → owner chip changes after the WhatsApp reply without reload.
- [x] **W5 Replay** `web/app/replay` — slider 10:00 → Sun 01:00, Play, list of conditional "If" events with Fire buttons, **split screen**: left "today" (events from `situations.json` as they happen without action), right "with Ticketanic" (cases, prevented events greyed out).
- [x] **W6 Knowledge & cards** `web/app/knowledge` — pending KB fixes as a diff (old → new, evidence links), drafted cards as YAML preview + plain-language summary; Approve / Edit / Reject; history with approver.
- [x] **W7 Live call — guest side** `web/app/live/[rsv]/guest` — chat box + big Call button (mic via Gradium token, WebSocket to `/live`).
- [x] **W8 Live call — staff side** `web/app/live/[rsv]/staff` — live transcript; **Auto / Assist** switch; Assist panel: detected facts, matching card, suggested next sentence, lookups (history, on-call, hotels). Tips update as text streams.
- [ ] **W9 Live input form** — small drawer on Radar: type a guest message, set a device value, add a booking.
- [ ] **W10 Polish for stage** — big type in demo mode, no console errors, phone width works.

---

## 4. AI + integrations (A)

- [x] **A1 Gemini client** `api/app/extract/gemini.py` — one wrapper: model name from env, JSON-schema structured output (see ai.google.dev structured-output docs), retries, timeout, **recorded-fallback switch** (`FALLBACK=1` returns saved responses).
- [x] **A2 Gradium client** `api/app/integrations/gradium.py` — server: create short-lived browser token (`GET /voice/token`); STT WebSocket `wss://api.gradium.ai/api/speech/asr` (set `json_config.language`, use `flush` for end of turn); TTS WebSocket `/api/speech/tts` streaming. Done when: say a sentence → text → spoken reply round trip works; measure latency.
- [x] **A3 Extraction** `api/app/extract/` — schemas and prompts:
  - `email_facts`: {building_ref, attribute, new_value, valid_from, valid_until, summary} (heating works, new door code, owner out of office, offer amount)
  - `message_claims`: {speaker, claims[{attribute, value, entity_hint}], promises[{text, due}], is_thanks}
  - `job_note_facts`: {unit, what_changed[{attribute, new_value}], fault_code, follow_up}
  - `field_reply`: {accepted, done, facts[], issues[]}
  - `availability`: people free text → {on_call_windows[], weekdays, city} (run once, staff can correct)
  Done when: the heating email yields "front building heating off Sat 08:00–~16:00"; job 31906841 yields router = FRITZ!Box 5590, SSID KB12-5G.
- [x] **A4 Vonage Messages** `api/app/integrations/vonage.py` — `send_whatsapp(to, text)` with a mock mode; inbound webhook parses text replies ("1" = accept, "2" = cannot) and **voice notes** (download audio → Gradium STT → A3 `field_reply` → event `field_voice`). Done when: real phone reply changes owner; voice note closes a step.
- [x] **A5 Vonage Verify** `api/app/auth/verify.py` — Verify v2 SMS workflow (JWT auth): start on login, check code. Done when: login needs the code.
- [x] **A6 Tavily** `api/app/integrations/tavily.py` — `search_hotels(near_address)`, `search_outage(provider, postcode)`; results stored as evidence with URL. Wording on screen: "candidate hotels".
- [x] **A7 Guest agent (Auto mode)** `api/app/agent/guest.py`
  1. Identify reservation (conversation id / phone).
  2. **On first partial transcript:** prefetch open cases for stay + unit + building, KB for unit → building → property → city (latest approved revision), unit facts.
  3. On end of turn: Gemini streaming with tools `get_case`, `get_kb`, `add_case_event`, `request_handover`.
  4. **Code guardrails** (check output before speaking): no door/keybox codes; no money amounts or promises; no times not present in the case; if the guest asks for money/move/hotel or confidence is low → `request_handover`.
  5. Stream sentences to Gradium TTS (voice) or return text (chat).
  6. Log guest words as `guest_msg` events (claims, not facts).
  Done when: Anna asks "any news?" → real next step from her case; asks for a hotel → handover.
- [x] **A8 Copilot (Assist mode)** `api/app/agent/copilot.py` — on each transcript update (debounced ~1 s): detected facts, matching card, next sentence (guest's language + agent's language), lookups. Pushed over `/live` WebSocket. Also used for chat cases without a card.
- [x] **A9 Playbook cards** `api/playbooks/` — write with the mentor from HOW_WE_WORK: §6 lockout (lock battery), §7 broken item / own boiler, §8 wifi, §9 not clean, §10 move + double booking, §11 building emergency (5/15/60 min), §1 late checkout, §3 extension; drafts for pests, noise, pets, platform disputes ("needs Arbio approval").
- [ ] **A10 Knowledge learning** (partial: draft + named approval in `learn.py`; no rule hit calls it yet) `api/app/agent/learn.py` — on R2/R3/R4 hit: Gemini drafts corrected KB text + evidence → `kb_revisions` status `pending` → approve → `approved` (new revision, approver name) → guest agent reads it next turn. Done when: Henrik's router question flips from wrong to right after approval in one session.
- [ ] **A11 Card learning** — when a case closes with `card_id=null`: Gemini drafts a card from its `case_events` → `cards` status `draft` → approve → active on the next matching hit.
- [x] **A12 Aikido** — connect the GitHub repo (read-only), scan, fix findings, save before/after to `docs/aikido-report.md`.

---

## 5. Integration checkpoints

| When | Checkpoint (all three) | Demo it to each other |
|---|---|---|
| **Sat 22:00** | Data in ClickHouse; R1 + R2 open the S02 case; radar shows it; real WhatsApp sent | Yes |
| **Sun 01:00 — freeze** | S02 end to end: dispatch → "1" → voice note → step done → replay split screen → Prevented | Yes. No new features after this |
| **Sun 05:00** | Live call Auto + Assist on S01; handover; S01 events re-plan and split; R3, R4 | Yes |
| **Sun 08:00** | Learning (Henrik wrong → right); live input; 2FA; failure path | Yes |
| **Sun 10:30** | Rule tests green; Aikido fixed; README + docs | — |
| **Sun 12:00** | Record video (script in `IMPLEMENTATION.md` §3) | — |
| **Sun 13:00** | Submit + opt in | — |

---

## 6. Demo prep (Sun morning)

- [ ] Seed script `make demo` resets ClickHouse, loads the pack, sets clock to Sat 10:00.
- [ ] Recorded fallbacks captured for every Gemini/Gradium/Tavily call in the script (`FALLBACK=1`).
- [ ] Phones: one "Sophie" phone allow-listed, charged, sound on.
- [ ] Quiet-room test of the live call; mic choice; latency measured.
- [ ] Backup video on the laptop.
- [ ] Rehearse 2-minute and 5-minute versions twice.

## 7. Submission checklist

- [x] Public repo, full source, first commit at the hackathon.
- [ ] README: what it is, screenshots, setup, `.env.example`, `docker compose up`, `make demo`, demo steps.
- [ ] `docs/architecture.md`, `docs/partner-tech.md` (each of the 6 partners and the file that uses it), `docs/api.md`, `docs/aikido-report.md`, `docs/demo-script.md`.
- [ ] 2-minute Loom.
- [ ] Submission form + competition opt-in before 14:00.
