# Ticketanic — Final Implementation Plan

**Status:** final, replaces the scope in `BUILD_PLAN.md` where they differ.
**Decision (Sat, after talking to the Arbio engineer):** Arbio's existing stack (Conduit, Nexus, ticket hub) does not matter. Be creative, but it must **work fully, Monday ready**.

So we own the whole path: **guest → Ticketanic guest agent → case → field person → proof → guest told → knowledge learned.** Nothing in the core loop is mocked.

---

## 1. What we build (scope that works fully)

| # | Feature | Layer | Real, not mocked |
|---|---|---|---|
| 1 | **Radar** — at any time T, shows all open cases: above water (a guest wrote) and below water (predicted) | 3 | Rules run on the loaded data |
| 2 | **Case engine** — scope (stay / flat / building), one owner, deadline, escalation, guest line, evidence; re-plans on every event | 3 | Every change is an event in ClickHouse |
| 3 | **Playbook cards** — readable YAML rules: trigger → steps → owner → escalation → guest line → done-when | the hard part | Cards are data, editable in the UI |
| 4 | **Live guest agent ("Auto" mode, like Gemini Live)** — the guest talks, the agent answers immediately by voice or chat, from the live case and our knowledge base; logs what the guest said; hands over when unsure | 1 | Gradium streaming STT/TTS + Gemini streaming, live |
| 5 | **Live copilot ("Assist" mode, like Cluely)** — when a human takes the call or chat, suggestions appear on screen while the guest is still talking: detected facts, matching card, next sentence to say, lookups (history, who is on call, hotels) | 2 | Same live stream, suggestions update as the transcript grows |
| 6 | **Field loop** — WhatsApp task to the field person, reply "1" to accept, voice note to close | 3 | Vonage + Gradium, real phones |
| 7 | **Knowledge base + learning** — our own KB (seeded from `knowledge.json` + unit notes); stale facts flagged; fix drafted; a person approves; new revision live for the guest agent at once | learning | Real write, real effect |
| 8 | **Live input** — staff can type a new guest message or event, or edit data (battery, booking); the system reacts | Monday | Same pipeline as the replay |
| 9 | **Replay clock** — plays Arbio's timed events through the same pipeline; split-screen "today vs Ticketanic" | demo | Replay = events in, same code |
| 10 | **Login with 2FA** — password + Vonage Verify SMS code | security | Vonage Verify v2 |

**Cut (not built):** ticket-hub and Slack output, case merge, Conduit/Nexus adapters, spend step-up approval (money decisions stay with a person in the UI).

---

## 2. What "Monday ready" means for us

1. **One command to run.** `docker compose up` (api + web); ClickHouse Cloud; `.env.example` lists every key.
2. **Works on new data.** Load any JSON in the pack's shape → radar fills. No situation ids in the code.
3. **Every button does something real.** No fake screens.
4. **Live input works.** A mentor can type "the lock at Top 12 is at 10%" or a new guest message, and a card appears or changes.
5. **Safe.** 2FA login; door codes masked on screen; the guest agent never sends codes or promises money; Aikido scan clean.
6. **Audit trail.** Every case change, approval and knowledge revision shows who, when and why.
7. **Tested.** Each rule has a test with a fixture from the data pack.

---

## 3. The demo

### 2-minute video (and the first 2 minutes of the live pitch)

| Time | What we show | Proves |
|---|---|---|
| 0:00 | Radar at Sat 10:00: "14 unread chats. 14 more problems no guest has written about." | Proactive |
| 0:15 | Studio 11 card: battery 9% × arrival 23:30 × one night person × two backup codes. Click **Dispatch** → a real phone buzzes → reply "1" → owner changes to Sophie | Layer 3, ownership |
| 0:35 | Sophie's voice note: "Batteries done, keypad green, keybox code checked" → task closes | Field proof (Gradium) |
| 0:45 | ★ Split-screen replay to 23:47: left, the lockout; right, the door opens | The wow |
| 1:05 | Anna (S01) **calls**. **Auto mode:** "Any news? It's getting colder." The agent answers at once from the case (technician options, the time). Anna: "Our son is sick, can you book a hotel?" → money decision → agent says a colleague joins now | Layer 1, live voice |
| 1:20 | **Assist mode:** Lena takes the same call. While Anna talks, the screen fills live: "child + cold → urgent", "same F.28 on 12 Nov", "all Berlin flats full tonight", 3 candidate hotels, a suggested sentence. We inject 16:45 (part on Monday): the case splits into guest / flat / next-guest cases | Layer 2 live + re-plan |
| 1:35 | Same symptom, different route: S04 cold shower → building case for HV Brandl; S01 → technician Kowalczyk | Knows the property |
| 1:40 | Learning: Henrik asks the guest agent about the internet → wrong answer (Vodafone Station). A staff member approves the fix (FRITZ!Box, from repair job 31906841). Ask again → right answer | Learns from staff |
| 1:55 | "From guest problem to fixed, same day. Often before the guest notices." | |

### Extra for the 5-minute live pitch
- **Failure path:** a judge clicks "Sophie does not answer" → escalation, owner moves.
- **Not hard-coded:** a mentor changes the Studio 11 battery to 60% → card disappears; adds an overlapping booking → new card.

---

## 4. Architecture

```
            Arbio data pack (JSON)          live input (staff form, guest chat, voice, WhatsApp)
                     │                                   │
                     ▼                                   ▼
            ┌──────────────────────── FastAPI (api) ────────────────────────┐
            │ loader ─► Gemini extraction ─► events/facts                    │
            │                       │                                       │
            │                ClickHouse (append-only)                       │
            │                       │                                       │
            │        rules (SQL) ─► case engine ◄─ playbook cards (YAML)     │
            │             │              │                                  │
            │   guest agent (Gemini + KB + case tools)   copilot drafts      │
            │             │              │                                  │
            │   Gradium STT/TTS     Vonage Messages (WhatsApp) + webhooks    │
            │                       Vonage Verify (login 2FA) · Tavily       │
            └───────────────────────────────────────────────────────────────┘
                     │
                     ▼
            Next.js (web): Login · Radar · Case view · Replay · Knowledge · Guest chat/voice
```

### Tech stack

| Part | Choice | Notes |
|---|---|---|
| Web | Next.js + Tailwind | 6 screens, see §6 |
| API | FastAPI (Python), Pydantic | One process; background task for the replay clock |
| Database | ClickHouse Cloud | Only store. Current state = `argMax(value, (ts, seq))`. Turn off auto-idling before the demo |
| AI | Gemini API, JSON-schema structured output | Extraction, guest agent, copilot drafts, card and knowledge drafts. Live on stage; recorded fallback only if the network fails |
| Voice | Gradium STT (`wss://api.gradium.ai/api/speech/asr`) + TTS | Browser connects with a short-lived token from our API. Languages EN, DE, FR, ES, PT |
| Messaging | Vonage Messages API (WhatsApp sandbox) | Allow-list demo phones; 100 messages/month; 24 h window; mock sender in development |
| 2FA | Vonage Verify v2 (SMS) | Trial: own number + up to 4 test numbers |
| Outside facts | Tavily search | Candidate hotels (S01), provider outage (S09) |
| Security | Aikido | Scan the repo, fix findings, report in `docs/` |
| Webhooks | Public URL for the API (tunnel or small cloud deploy) | Vonage must reach our webhook |

### Data model (ClickHouse)

| Table | Key columns |
|---|---|
| `events` | ts, seq, kind (guest_msg, device, email, job, call, booking, field_reply, staff_input), entity_ids, payload, source_file, source_id |
| `facts` | entity_type, entity_id, attribute, value, ts, seq, source, confidence |
| `case_events` | case_id, ts, seq, type (opened, scoped, assigned, step_done, replanned, escalated, closed), data, actor |
| `cards` | card_id, version, yaml, status (draft, approved), approved_by, ts |
| `kb_revisions` | entry_id, revision, text, links, status, approved_by, evidence, ts |
| `messages` | conversation_id, ts, from (guest, agent, staff, field), channel (chat, voice, whatsapp), text |

### Rules (build in this order)

| Rule | Joins | Demo case |
|---|---|---|
| R1 battery vs arrival | vendor_b lock battery × arrival time × night cover | S02 |
| R2 source conflict | same attribute, two sources, two values | S02 keybox, S09 router |
| R3 email changes a fact | email fact × knowledge, linked by building | S04 heating, S05 door code |
| R4 bot claim vs data | what the guest agent or old auto-reply said × amenity status / KB | S05 washer, S09, S10 |
| R6 schedule clash | agreed checkout vs cleaning; code expiry vs agreed stay | S05, S06 |
| R8 open loop | repeat fault; next guest into an open problem; promise past due | S01, S12 |
| R5, R7 | calendar overlap; next-guest needs | S08, S05 sofa bed (if time) |

### Live conversation design (one stream, two modes)

```
guest voice ─► Gradium streaming STT (partial text every ~80 ms frame, semantic end-of-turn)
                    │
                    ├─► context prefetch on the FIRST words: reservation, open cases, KB for that flat
                    │
                    ├─► AUTO mode:   Gemini streaming answer ─► Gradium streaming TTS ─► guest hears it
                    │
                    └─► ASSIST mode: Gemini on the growing transcript ─► live tips on the staff screen
```

- **Why it feels instant:** we do not wait for the guest to finish. Partial text starts the context lookup at once; when Gradium signals end of turn (`flush`), the case data is already loaded; Gemini's answer streams into Gradium TTS sentence by sentence.
- **Auto mode (Layer 1):** the agent speaks. Tools: `get_case`, `get_kb`, `add_case_event`, `request_handover`.
- **Assist mode (Layer 2):** a human speaks; the screen shows facts detected so far, the matching card, the next sentence, and lookups. Tips update as the transcript grows.
- **Handover:** one button (or the agent itself) switches Auto → Assist mid-call; the human sees the whole transcript and the case.
- **Guardrails in code:** no door codes, no money promises, no dates the case does not have; money or low confidence → handover with a summary. What the guest says becomes a case event, not a fact until checked.
- **Chat** uses the same path without STT/TTS.
- **Latency target:** first words back about 1 second after the guest stops (target, measure on day 1).
- **Languages:** voice in EN, DE, FR, ES, PT (Gradium); other languages by chat.
- **Why Gradium and not Gemini Live for audio:** Gradium is the voice partner; Gemini does the thinking. Gradium's open-source `gradbot` (STT + LLM + TTS) is a starting point.

### Learning loop
- **Facts:** rule R2/R3/R4 finds a stale KB entry → Gemini drafts the new text with evidence → staff approves → new `kb_revisions` row → the guest agent reads it on the next question.
- **Procedures:** a case closed by hand without a card → Gemini drafts a card from the case events → staff approves → card goes live.
- Nothing goes live without a named approver. Guest claims never become facts directly.

---

## 5. Repo layout

```
ticketanic/
  api/
    app/
      contracts/     shared Pydantic models (change by reviewed PR only)
      db/            schema.sql + ClickHouse client
      loader/        load data pack → events, facts
      replay/        situations → timed replay events
      rules/         R1..R8 as SQL + runner
      engine/        case engine, card matcher, escalation timer, clock
      cards/         load + validate playbook YAML
      extract/       Gemini prompts + JSON schemas
      agent/         guest agent + copilot + learning loop
      integrations/  vonage.py, gradium.py, tavily.py
      auth/          password + Vonage Verify
      routers/       FastAPI routes (stubs serve app/fixtures while USE_FIXTURES=true)
    playbooks/       playbook YAML (seeded from HOW_WE_WORK)
    tests/
  web/               Next.js app
  docs/              architecture.md, partner-tech.md, api.md, security.md, judging.md
  docker-compose.yml, .env.example, Makefile, README.md
```

---

## 6. Screens

1. **Login** — password, then SMS code.
2. **Radar** — two lanes (above / below water), clock, filter by city/building.
3. **Case view** — next step first, owner chip, deadline, evidence chips (open raw source), guest line, Dispatch / Escalate / Approve buttons, timeline of events.
4. **Replay** — clock slider, split screen today vs Ticketanic.
5. **Knowledge & cards** — pending fixes and drafted cards with diff, Approve / Edit / Reject, history.
6. **Live call** — guest side (chat box + call button) and staff side (live transcript, Auto/Assist switch, live tips panel).

---

## 7. Work split (3 people)

| Area | Owns | First deliverable |
|---|---|---|
| **Engine** | ClickHouse schema, loader, rules, case engine, escalation, replay, tests | R1 + R2 fire on S02 from the raw JSON |
| **Web** | All 6 screens, design, split screen | Radar + case view on live API data |
| **AI + integrations** | Gemini extraction, live call (Auto + Assist), KB learning, Vonage, Gradium, Tavily, Aikido | WhatsApp out + reply webhook on a real phone; then a streaming voice round trip |

Write playbook cards together with the Arbio mentor (1 hour, early).

---

## 8. Milestones

| By | Done means |
|---|---|
| **Sat 22:00** | Data loaded into ClickHouse. R1 + R2 open the S02 case. Radar shows it. WhatsApp to a real phone works. |
| **Sun 01:00 — scope freeze** | S02 end to end: dispatch → reply → voice note → close → split-screen replay. No new features after this. |
| **Sun 05:00** | Live call: Auto mode (Anna) with streaming STT → Gemini → TTS; Assist mode tips panel; handover switch. Replay injects S01 events; case re-plans and splits. R3, R4. |
| **Sun 08:00** | Learning loop (Henrik wrong → approve → right). Live input form. 2FA login. Failure path. |
| **Sun 10:30** | Aikido scan + fixes. Rule tests green. README, docs, `.env.example`. |
| **Sun 12:00** | Record the 2-minute video. |
| **Sun 13:00** | Submit (1 h buffer). Opt in to the competition. |
| **Sun 15:30** | Live demo. |

---

## 9. Done criteria per demo beat (test each before recording)

- [ ] Fresh `docker compose up` + load → radar shows 14 chat cases + hidden cases.
- [ ] Dispatch sends a real WhatsApp; reply "1" changes the owner within seconds.
- [ ] Voice note (Ogg/Opus) → Gradium → task closed with the transcript as evidence.
- [ ] Replay to 23:47 shows both lanes correctly.
- [ ] Anna's call, Auto mode: agent answers about 1 s after she stops, with the case's real next step; no code, no money promise.
- [ ] Hotel request → handover → Assist mode: tips appear while she is still talking.
- [ ] Injected 16:45 event splits the case into 3.
- [ ] Henrik: wrong answer → approve fix → right answer, same session.
- [ ] Changing the battery to 60% removes the S02 card.
- [ ] "Sophie does not answer" escalates and moves the owner.
- [ ] Login needs the SMS code.

---

## 10. Risks

| Risk | Plan |
|---|---|
| Too much to build | Freeze at Sun 01:00. If late, cut in this order: R5/R7, failure path UI polish, Auto-mode voice (keep Auto chat + Assist live tips). Never cut the S02 loop, the live Assist tips, or the learning beat. |
| Voice feels slow | Prefetch context on partial text; stream TTS by sentence; measure latency on day 1; keep answers short. |
| Live API fails on stage | Recorded fallback switch for Gemini/Gradium/Tavily; deterministic replay; backup video. |
| Vonage limits | Allow-list phones tonight; mock the sender in development; 100 messages/month. |
| Webhook not reachable | Set up the public URL first thing tonight. |
| Guest agent says something wrong | Guardrails in code, not only in the prompt; hand over when unsure. |
| "Hard-coded" | Live data edit on stage; no situation ids in code. |

---

## 11. Questions still open (ask the mentor)

1. If we fix a problem before the guest notices, can we close the ticket without messaging the guest?
2. If the same problem keeps happening, should the system suggest a new rule? Who approves it?
3. How much compensation can the guest team give without a manager?
4. Which cleaning companies can also do small repairs?
