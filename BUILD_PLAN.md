# Arbio Hackathon — Solution Proposal

> **Update (Sat evening):** the Arbio engineer said the existing stack (Conduit, Nexus, ticket hub) does not matter and the product must work fully, Monday ready. We now build our own guest agent and knowledge base. **`IMPLEMENTATION.md` is the final build plan** and replaces this file where they differ. Conduit positioning below is no longer needed in the pitch.

**Author:** Team Ticketanic
**Product name:** Ticketanic
**One-line pitch:** See the iceberg before the guest hits it. Ticketanic finds tonight's guest problems in Arbio's own data at 10:00 this morning, gives each one an owner and a next move, and keeps the case true as the day changes.

| | |
|---|---|
| Track | Arbio — "From Guest Problem to Fixed" |
| Submit + competition opt-in | **Sun 29 Nov, 14:00** |
| Live demos | Sun 15:30 (finalists: 5-minute pitch) |
| Data pack | `~/Desktop/arbio-bbh-2026` (snapshot Sat 28 Nov 10:00) |
| Organizer interview | `~/Downloads/message.txt` |

Every fact in this file was checked against the data pack, the transcript, the hackathon page, or the official partner docs. Anything not confirmed is marked **UNVERIFIED**.

---

## Problem

**Who is the primary user?**
The Guest Communication agent who takes over a case. Second user: the on-call field person (Property Management on site, for example Sophie in Berlin). The field person is in apartments and at appointments and does not read Slack.

**What specific problem are we solving?**
The link between "problem reported" and "problem fixed" is broken.
1. A case starts only when a guest complains. The facts that predict the problem are already in Arbio's systems, but in places nobody reads together: lock telemetry, the ops mailbox, the cleaning plan, knowledge entries, bookings, old chats.
2. When a person takes over, they read the whole chat, write tickets by hand, send them to teams in Slack, and chase them. It takes days.
3. The auto-reply bot answers from stale knowledge and is wrong with confidence. It made the problem worse in 5 of the 14 example situations.

**What evidence supports this problem?**

From the organizer interview (her words):
- "To link between problem reported to problem fixed… that I don't need the guest to follow up." Target: report to fix on the **same day**.
- "We mine our reviews to make sure that the problem never occurs and the guest never has to call us."
- Property managers "don't have time to see how many notifications on Slack they might have."
- "It's still very manual. It takes a lot of days."

From the challenge text: "A system can know everything about a case and still not know the next move."

From the data at 10:00 (all confirmed):
- **14 conversations are unread** in the inbox.
- **14 more problems exist that no guest has reported** (list in Appendix E).
- **The bot was wrong in 4 situations, and repeated a bad note in a 5th.** In S04, S05, S09 and S10 other data already contradicted what it said. In S03 it copied the unit note, and the mould history shows that advice does not work:

| Situation | What the auto-reply said | What the data already said |
|---|---|---|
| S03 mould (the note is the problem) | "Open the window for 10 minutes after showering" | The unit note on `unt-f781c5368a2e` says to tell guests this; `kne-49ac76f409fb` shows mould came back 03/2025, 01/2026, 10/2026 anyway |
| S04 cold shower | "It can take about a minute until the water gets warm" | Unread email `9acba215`: front-building heating works Sat 08:00–16:00 |
| S05 washing machine | "Yes, the apartment has a washing machine and a dryer" | `ame-a1e9890dae9b` is `out_of_order`; job `31730940`: part delivery date unknown ("maybe 1 to 2 weeks") |
| S09 internet | "Unplug the Vodafone Station" | Job `31906841` (15 Nov): replaced by a FRITZ!Box 5590, network KB12-5G |
| S10 noise | "Of course!" (friends for dinner) | `kne-8ec212f630fe`: max 4 guests, owner wants no visitors after 22:00 |

**Why do existing solutions fail?**
- **Conduit** (conduit.ai lists Arbio as a customer). Conduit is strong: guest chat and voice (including a night voice agent that issues a new door code), and **Conduit Operations** agents that run "on a schedule or when something happens", assign cleans and repairs, give field staff a mobile app, and check cleaning videos "before the next guest arrives". Do not claim Conduit only reacts. What Conduit's pages do not show: joining lock telemetry × arrival time × night staffing × conflicting knowledge entries × unread ops email, and checking the bot's own claims against the data. Conduit reads Nexus; when Nexus is wrong, Conduit is wrong. **Ticketanic is the truth layer that feeds Conduit**, not a replacement.
- **Breezeway-style ops tools.** They turn one signal, such as a low lock battery, into a task. They do not combine battery × arrival time × night staffing × a conflicting backup code × an unread building email.
- **Arbio's ticketing hub.** It exists, but in her words "we haven't implemented it in a way that it puts a bridge between the guest communication team and the person that's going to fix the issue." So we plug into the hub; we do not replace it.

---

## Proposed Solution

**What are we building?**
A case engine with a radar.
1. **Load** all data as facts and events with a source for each one.
2. **Run collision rules** to find problems before a guest writes.
3. **Open a case** for every hit and every new guest message. A case has a scope (reservation, unit or building), one owner team, an SLA, a next move, a "done when" rule, and one short line for the guest.
4. **Re-plan** the case when a new event comes in.
5. **Dispatch** the next move to the field person's phone. They answer by voice or one tap.
6. **Fix knowledge at the source.** A contradiction becomes a proposed edit that a Guest Communication person approves.

**How does it solve the identified problem?**
- The case starts at the first signal, not at the complaint. Many cases are **prevented**.
- One owner and one next move at all times. Nothing falls between teams.
- The field person gets one task list on their phone, not 20 Slack pings.
- A case closes only when the fix is confirmed and the guest is told (Arbio's rule).
- The data Conduit reads gets corrected, so the bot stops repeating the same wrong answer.

**One complete user journey (S02, Lindenhof Studio 11):**
1. **10:00** Radar card below the waterline: "23:47 tonight: Daniel locked out of Studio 11." Evidence chips:
   - lock battery 9% (`sml-a8eb8ee4c426`)
   - arrival about 23:30 (`rsv-198d6c3f0eda`)
   - night cover is one person on the phone (Marek, remote)
   - backup keybox code conflict: 1937 (`kne-c0ef2ad3446e`) vs "2580 (changed 10/2026?)" (`unt-04d1cfc2733a`)
   - Daniel arrives into the front building. Unread email `9acba215` planned heating works until about 16:00; the S04 16:10 event then says heating returns only on Monday
2. The playbook card gives the next move: Sophie (on call Sat and Sun, has a car and the spare keys box) changes the 4×AA lock batteries before 18:00 and tests which keybox code works.
3. The agent clicks **Dispatch**. Sophie gets a WhatsApp and replies "1" to accept. The owner on the card changes to Sophie.
4. The code conflict shows a "fix knowledge" proposal on the case card.
5. Gemini drafts one short message to Daniel: the front building may have no heating or hot water tonight. The guest line says only what he needs.
6. **14:00** Sophie sends a voice note: "Batteries done, keypad green, keybox code checked." Gradium transcribes it. The task closes with the note as evidence. Lena approves the knowledge fix with the code Sophie confirmed.
7. **18:30** Split-screen replay: in the left lane (no Ticketanic) the "battery critical 5%" alarm fires. In the right lane it never fires, because the batteries were changed at 14:00 and the lock reports a normal level. The case is closed as **Prevented**.
8. **23:46** The door opens. The 23:47 "door does not open" message never happens.

**How it maps to the three layers in the brief:**

| Layer | What Arbio asked for | What Ticketanic does | Strength |
|---|---|---|---|
| **1. Solve without a person** | Voice or chat that handles the case end to end | Problems solved before the guest writes. Simple cases with an approved card send the guest line by themselves (S09: FRITZ!Box steps; S13: "no pets in this building". Julia's cancellation is a money decision, so a person decides it). A guest voice line (Gradium) answers a caller from the live case (S01, Anna). | Medium |
| **2. Help the person who takes over** | Listens while the conversation is going, suggests what to say, looks things up | The case view shows the evidence, the next move, and a drafted reply in the guest's and the agent's language. Tavily looks up hotels, pharmacies, outages. Live call assist (nice to have): Gradium transcribes Marek's 23:52 night call with Daniel and the case shows tips as he talks. | Medium |
| **3. Manage everything behind it** | Tickets that know who owes what, change themselves, show the owner | The case engine: scope, owner, SLA, child tasks per team, "done when", re-plan on every event. | Strong |

How Layer 3 meets each line of the brief:
- **"Knows which team still has something to do":** child tasks per team, each with owner and state.
- **"Changes its own tickets when something new happens":** in S01, the 11:40 technician offer and the 16:45 "part arrives Monday" re-plan the case. It splits off a unit case for the boiler and proposes a hotel.
- **"Some belong to one reservation, some to the apartment, some run across several":** the front-building heating is a building case and the parent of Sarah's (S04) and Daniel's (S02) reservation cases.
- **"Ownership obvious at every step":** the owner chip changes when Sophie accepts.
- **"The guest should know what is going on, without hearing more than they need":** one guest line per case, separate from internal notes.
- **"Not know the next move", and "when to escalate":** playbook cards hold the next move, an `escalate_when` rule and an `update_guest_every` interval (from HOW_WE_WORK §11: first guest message within 5 min, call again at 15 min, Property Management lead decides at 60 min). Arbio's own team approves each card.

**Pitch line for Layer 1:** "Arbio already has Conduit for guest chat. We make Layer 1 better two ways: many problems never reach the guest, and the knowledge Conduit reads is now correct." Say it out loud, or a judge will say we skipped Layer 1.

---

## Innovation

**What makes our solution different?**
- **Proactive.** A ticket that prevents a ticket.
- **Cross-source collisions.** The value is the join, not one alert.
- **Bot claim audit.** Every claim the auto-reply makes is checked against the data.
- **Readable playbook.** Cards a person reads, edits, and approves; not a hidden prompt.
- **Promise ledger.** Every promise in a chat, by a human or the bot, becomes an obligation with a due time (S12: "Guest Experience will get in touch", Tomás, 12 Nov — nobody owned it).
- **Cleaner-first routing.** The interview says to try the cleaner who is already on site before a technician. Today the cleaning plan has cleaners only at Kanalblick Loft (Olena, 11:30) and Hofgarten Top 7 (Dario, 11:00; at 10:20 Sauber & Co moves it to 12:00), none at Lindenhof. So for S06 the cleaner is the first move; for S01–S04 it is Sophie.

**Why is AI necessary?**
- The hidden facts are in free text: German emails, guest chats in English, German and Italian (guests prefer en, de, it, fr, es), technician notes. Gemini turns them into typed facts and promises.
- Replies must be in the guest's language. Guest Communication staff in the data speak de, en, pt, es, tr, pl; nobody speaks Italian (S14).
- Field staff speak; they do not type. Gradium turns voice notes into case events.
- **The cards decide. The AI reads and drafts.** Money, door codes and moves are never decided by the model alone.

**Why would Arbio choose our solution over its existing workflow?**
- It is the radar that feeds Conduit and the ticketing hub. It replaces nothing.
- It runs on their data shapes (the pack mirrors their schema).
- It fixes the data Conduit reads.
- It measures the metric she asked for: report to fix on the same day.

---

## MVP Scope

**Must have**
1. **Radar + case engine.** Fact and event store, the 5 rules the demo needs first (R1, R2, R3, R4, R6; add R5, R7, R8 only if time), cases with scope, owner, SLA, next move, escalation, guest line, evidence chips. Two lanes: above water (a guest wrote) and below water (predicted). The unread chats become cases too (13 real requests; one is a thank-you). Gemini extracts facts from the whole pack once (results committed) and runs live on every injected event.
2. **Replay clock with split screen.** Plays the timed events from `situations.json`. Left: what happens today. Right: what happens with Ticketanic. Cases re-plan and close as Prevented.
3. **Failure path.** A judge clicks "Sophie does not answer". After the `escalate_when` time the case re-plans: next on-call person, owner chip moves, guest line updates. This proves "changes its own tickets" and "ownership obvious at every step".
4. **Playbook loop (the hard part of the brief).** Card view with edit and Approve. A "fix knowledge" and a "flag missing knowledge" button on each case card (no separate inbox screen). A human resolution proposes a new card; a person approves it; it fires on the next replay.
5. **Field loop over WhatsApp only.** Vonage dispatch, reply "1" to accept, WhatsApp voice note back (Ogg/Opus, which Gradium STT accepts), task closes with evidence. No separate mobile app.
6. **Staff login with 2FA.** Password + Vonage Verify SMS code. Required for the Vonage side challenge ("verify identity beyond a password").

**Build order:** S02 end to end, split screen included, by Sat 23:00. Widen only after that.

**Nice to have**
1. **Guest voice line (Layer 1).** Anna calls (S01); the voice agent listens, answers from the case state, and logs the call. Needed for the Gradium voice prize ("listens and talks back").
2. **Live call assist (Layer 2).** Gradium transcribes an agent's call; the case shows tips during the call.
3. **Spend approval.** Internal sign-off with a Vonage Verify code for money above Guest Communication limits. Owner consent is a separate task: Property Management asks the owner in writing (HOW_WE_WORK rule; Lindenhof owner wants a call before repairs over €300).
4. **Hub and Slack output.** Push each case to Arbio's existing ticketing hub (mocked) and a summary to the ops Slack channel. Not partner tech.
5. Rules R5, R7, R8; case merge; promise tracking (folded into R8).

**Out of scope**
- Real writes to the PMS, channel manager, Conduit, Nexus or OTAs. The guest channel is a simulated inbox.
- Real lock hardware. Device events are replayed.
- Learned (ML) rules. Rules are hand-written and generic.
- More than 8 rules and 3 deep situations.

---

## Technical Architecture

- **Frontend:** Next.js + Tailwind. Screens: Login, Radar, Case view (with card and knowledge buttons), Replay split screen.
- **Backend:** FastAPI (Python). Loader, rule runner, case engine, replay driver, Vonage webhooks, and a token endpoint for Gradium (the server gets a short-lived single-use token; the browser connects with `?token=`, so the API key never reaches the browser).
- **Database:** ClickHouse Cloud, append-only. Current state = `argMax(value, (ts, seq))` with `ts <= replay_time` (the `seq` tie-breaker keeps the result stable when two rows share a timestamp). One database only. Turn off Cloud auto-idling before the demo.
- **AI reasoning:** Gemini API with JSON-schema structured output for extraction and drafts. YAML playbook cards decide the next move.
- **Core workflow:**

```
data pack JSON + situations.json timed events
        │
        ▼
 loader ─► facts / events (ClickHouse, append-only, every row keeps source file + id)
        ▲
        │  Gemini: emails, chats, technician notes, voice transcripts → typed facts + promises
        │
 8 collision rules (SQL over facts at time T)
        │
        ▼
 case engine ─► playbook card ─► scope, owner team, SLA, next move, guest line, done-when
        │
        ├─► Radar / Case view / Replay (Next.js)
        ├─► Field phone: Vonage WhatsApp out ─► reply / Gradium voice note in ─► case event
        ├─► Guest voice line: Gradium STT ─► Gemini over case state ─► Gradium TTS
        └─► "fix knowledge" on case card ─► human approves ─► new fact (source = approver)
```

**Data model (ClickHouse tables):**

| Table | Columns |
|---|---|
| `facts` | entity_type, entity_id, attribute, value, source_file, source_id, observed_at, confidence |
| `events` | ts, kind (guest_message, device, email, job, call, booking), entity_ids, payload, source |
| `case_events` | case_id, ts, type (opened, scoped, assigned, step_done, replanned, merged, closed), data |
| `promises` | text, made_by, made_at, due_at, case_id, kept |
| `cards` | id, version, trigger, scope, owner_team, priority, steps, guest_line, done_when, approved_by |

**The 8 generic rules:**

| Rule | What it joins | Catches |
|---|---|---|
| R1 battery vs arrival | vendor_b lock battery × arrival time × night cover | S02 |
| R2 source conflict | same attribute, two sources, two values | S02 keybox, S09 router, S05 door code |
| R3 email changes a fact | unread email → fact vs knowledge, linked by building | S04 heating, S05 code from 1 Dec |
| R4 bot claim vs data | auto-reply claim × amenity status / knowledge | S03, S04, S05, S09, S10 |
| R5 calendar conflict | overlapping paid bookings; extension vs next booking | S08, S07 |
| R6 schedule collision | agreed checkout vs cleaning time; code expiry vs agreed stay | S05, S06 |
| R7 next-guest needs | guest count, pets, items × cleaning job, fees, unit notes | S05 sofa bed + towels, S06 pet fee, S14 cot |
| R8 open loop | promise past due; repeat fault; next guest into an open problem | S12, S01 (Hannah 1 Dec), S11 (Mateusz) |

**Playbook card example (YAML):**
```yaml
id: lock_battery_before_arrival
trigger: lock.provider == vendor_b AND lock.battery < 20 AND arrival.time > night_cover.start - 1h
scope: reservation
owner_team: property_management_de
priority: high            # HOW_WE_WORK: high = within 2 hours
steps:
  - change 4xAA lock batteries before 18:00
  - test backup keybox code, report which one works
guest_line: none unless arrival is at risk
escalate_when: not accepted within 2h OR not done by 18:00 -> property management lead
update_guest_every: null       # guest not affected unless escalated
done_when: field confirms AND lock reports battery normal
close_as: prevented            # guest never affected; needs Arbio OK (question 2)
source: HOW_WE_WORK §6 + kne-c0ef2ad3446e
```

Decision cards come from HOW_WE_WORK: §6 lockout, §7 broken item (also a boiler in one flat, like S01), §8 wifi, §9 not clean, §10 move and double booking, §11 building emergency (whole building, like S04), §1 late checkout, §3 extension. HOW_WE_WORK says: "Pests, noise complaints, disputes with booking platforms and pets… There is no written process for some of these at all." We write those as **draft cards** and mark them "needs Arbio approval". S12 (Owen threatens an Airbnb case) uses the platform-dispute draft.

**When a case is done.** Arbio's rule: fix confirmed and guest told. We keep it. "Prevented" applies only when the guest was never affected: the fix is confirmed and no guest message is needed. We ask Arbio to approve this state.

**Work split by area (3 people):**
- **Engine:** ClickHouse schema, loader, rules, case engine, replay.
- **UI:** Login, Radar, Case view, split screen.
- **Integrations + playbook:** Gemini, Vonage, Gradium, Tavily, Aikido; write cards with the Arbio mentor.

**Repo layout (public GitHub):**
```
ticketanic/
  web/            Next.js app
  api/            FastAPI: loader/, rules/ (SQL), cards/ (YAML), engine/, replay/, integrations/
  data/           README pointing to the Arbio data pack
  docs/           architecture.md, partner-tech.md, api.md, aikido-report.md, demo-script.md
  README.md       setup, env vars, run, demo steps
```

---

## Partner Technologies

The rule is **at least 4** of the partner technologies listed under Resources. We use all 6.

| Partner | Use case | Why necessary | Side prize proof |
|---|---|---|---|
| **Google Gemini** | Structured extraction of facts and promises from emails, chats, notes, voice transcripts; guest and agent drafts in their languages | The hidden facts are free text in many languages | Gemini runs live in the core path on stage (extraction + drafts); the cache is only a fallback if the network fails |
| **ClickHouse** | Append-only fact and event store; rules as SQL; state at any time T for replay; report-to-fix metrics | Time travel over an event log is the core of replay and re-planning | All state and every rule run on ClickHouse |
| **Gradium** | Field voice notes → case events (STT); guest voice line for S01 (STT + TTS, realtime listen and talk back) | Field staff are hands-busy; voice is how they report | Realtime STT over `wss://api.gradium.ai/api/speech/asr` (`json_config.language` is required), TTS over the `/api/speech/tts` WebSocket. Languages: EN, FR, ES, DE, PT (not Italian). The voice line is needed to compete for the voice prize; Gradium's open-source `gradbot` combines STT + LLM + TTS |
| **Vonage** | Login 2FA with Verify v2 (SMS); WhatsApp dispatch to field staff (Messages API sandbox) | Identity beyond a password; reach staff where they are | Working 2FA on login. Trial account: SMS only to your own number and up to 4 verified test numbers. Sandbox: allow-listed numbers, 100 messages/month (then HTTP 429), 24-hour window, no templates. Mock the sender during development |
| **Tavily** | Candidate hotels near the flat (S01); optional: provider outage (S09) | Some next moves need facts that are not in Arbio's data | Results attached as case evidence. Say "candidate hotels", never "books a hotel": Tavily returns web pages, not live availability |
| **Aikido** | Scan the repo, fix findings, keep the report in `docs/` | Clean, secure repo; door codes and guest data are sensitive | Before/after scan in the README |

---

## Demo

**Which Arbio scenarios will we demonstrate?**
- **Deep:** S02 (lockout), S04 (building heating), S05 (Carlos: cleaner clash, washer, sofa bed, door code), S01 (live re-plan + guest voice line).
- **Quick cards:** S08 (double booking), S12 (old promise), S09 (knowledge fix).
- **All 14** appear on the radar (coverage in Appendix D).

**What happens before using our product?**
Saturday 10:00. 14 unread chats. The heating email and the door-code email are unread. The cleaner arrives at the loft at 11:30, but the guests were told 12:30. At 23:47 Daniel stands in the staircase with his suitcase; at 23:58 his phone is at 8%, and the night person has two backup codes and does not know which is right.

**What changes after using our product?**
At 10:00 the radar shows the 14 chats as cases plus 14 problems no guest has reported. Each has an owner and a next move. Sophie changes the batteries at 14:00. Sarah and Daniel get the heating notice. Olena moves to 12:30 and makes the sofa bed for 5. Carlos learns about the washer before he arrives. The double booking is caught 6 days early. Owen's promise is flagged before his review deadline tonight.

**What is the main wow moment?**
The split-screen replay at 23:47: on the left the lockout happens; on the right the door opens.

**2-minute video script:**
- **0:00** "Saturday 10:00. Arbio's inbox has 14 unread chats. Ticketanic finds 14 more problems no guest has written about."
- **0:15** Open the Studio 11 card. Evidence chips light up. Open the front-building card: one building case links S04 and S02.
- **0:35** Dispatch to Sophie. A phone on camera buzzes. Reply "1". The owner changes.
- **0:50 ★** Split-screen replay to 23:47. Left: "lock not reachable", "standing in the staircase", "8% battery". Right: no battery alarm, the door opens at 23:46. Counter (labelled "in this replay"): guest messages avoided, night calls avoided.
- **1:05** Failure path: "Sophie does not answer." After the escalation time the case moves to the next on-call person, the owner chip changes, the guest line updates.
- **1:20** Inject S01 11:40 (technician €180 today or Monday at the normal rate). The case re-plans: urgent (a 2-year-old, 15 °C), no free Berlin flat tonight → candidate hotels via Tavily; €180 is under the owner's €300 call threshold, but Guest Communication spend limits are unknown, so it goes to an approval step. Banner: same F.28 on 12 Nov, €4,380 boiler quote waiting, next guest Hannah on 1 Dec.
- **1:40** Knowledge fix on the S09 card: "Vodafone Station → FRITZ!Box, evidence job 31906841." Approve.
- **1:55** "Report to fix, same day. Better: no report."

---

## Why We Should Win

- **Technical complexity:** multi-source fact fusion with provenance, event-sourced cases with time travel, cases that change their own scope and split, multilingual extraction, voice and messaging in the loop, 2FA.
- **User experience:** one radar, one card per problem with the next move first, one reply for the field person, a split screen anyone understands in 5 seconds.
- **Creativity:** a ticket that prevents a ticket. An audit layer under the existing bot, not another bot. The Titanic theme fits the team name.
- **Monday readiness:** runs on Arbio's real data shapes, sits next to Conduit and Nexus, rules are readable and approved by their own team.

**What past winners show** (Big Berlin Hack): the Oct 2025 overall winner had one simple, emotional demo. The Apr 2026 Qontext track winner had deep, inspectable engineering (knowledge graph with provenance on every fact). We need both: the 23:47 story and the evidence chips that open the raw source.

---

## Business Impact

**What measurable improvement can we demonstrate?** (counted live in the replay, no invented numbers)
- Problems found before the guest wrote vs after.
- Guest messages and night calls avoided per situation.
- Time from first signal to owner assigned, and to fix confirmed.
- Wrong bot claims caught: 4 of 14 situations, plus one bad note (S03).

**How does this reduce report-to-fix time?**
The case starts at the first signal. Owner and next move are set at once. The field person gets the job on their phone and confirms by voice. No Slack round trip, no hand-written tickets.

**How does this reduce employee workload?**
- No reading whole chats to write tickets; the case comes drafted with evidence.
- No chasing; the case knows who still owes what.
- Knowledge is fixed once, so the same wrong answer stops coming back.

---

## Feasibility and Risks

**Clock milestones (it is Sat afternoon now):**
- **Sat 17:00** Repo, ClickHouse schema, loader, Next.js shell.
- **Sat 20:00** R1 + R2 fire on S02; radar shows the card with evidence.
- **Sat 23:00 — scope freeze.** S02 end to end: case, WhatsApp dispatch, replay, split screen.
- **Sun 03:00** Failure path, S04 building case, S05, remaining must-have rules.
- **Sun 08:00** 2FA login, playbook loop (card approve + knowledge fix buttons), S01 re-plan, voice line if time. Record fallback responses (used only if the network fails).
- **Sun 10:30** Aikido scan and fixes. README, docs.
- **Sun 12:00** Record the 2-minute Loom. **Sun 13:00** submit (1 hour buffer). **14:00** deadline and opt-in.
- **Sun 15:30** Live demo; 5-minute pitch ready.

**Major technical risks:**
1. **Live API fails on stage.** Run live; keep recorded responses as a fallback switch; deterministic replay; backup video.
2. **Scope creep.** Freeze at Sat 23:00. Replay before polish.
3. **"Hard-coded to the pack."** Rules use generic fields. On stage, let a mentor change a battery level or add a booking and re-run.
4. **Dense radar UI.** One card per case, next move first, evidence folded away.
5. **Vonage limits.** Allow-list the demo phones tonight; send a first message inside the 24-hour window; mock the sender in development (100 messages/month). Verify SMS on a trial account reaches only 4 test numbers.
6. **The wow is the most obvious situation.** Other teams will also build S02. Our difference on stage: the evidence chain across 5 sources, the failure path, and the knowledge fix.
7. **"Arbio planted these problems."** Rules use generic fields; prove it live (Appendix G).
8. **ClickHouse Cloud idles.** Turn off auto-idling before the demo.

**Unverified assumptions:**
- Vonage WhatsApp reply buttons in the sandbox (templates are not enabled there). Plan: reply "1" by text.
- Gradium works from the browser through our proxy for German and English voice notes.
- Tavily returns a real outage page for a made-up outage. Fallback: the S09 10:50 event in the data.
- The automatic check-in message on 1 Dec reads the building `defaultCode` (still 4471). Tobias's check-in message included the door code, so this is likely, but not confirmed.
- Arbio accepts "Prevented" as a closed state when no guest was told.
- Compensation limits: HOW_WE_WORK leaves out the amounts.
- Which cleaning partner has its own technical team: not in the data.

**External dependencies:**
ClickHouse Cloud, Gemini API, Gradium API, Vonage (Verify + Messages sandbox), Tavily API, Aikido. Credit codes are on the hackathon Partners page.

**Questions for Arbio (ask the mentor today):**
1. Does Conduit or Nexus already catch a conflict like keybox 1937 vs 2580, or an unread building email? Do you already run Conduit Operations?
2. Is "Prevented" (fixed before the guest noticed) a valid way to close a case?
3. Compensation limits for Guest Communication vs Guest Experience?
4. Which cleaning partners have a technical team?
5. Where do field staff accept tasks today: WhatsApp, Slack, or an app?
6. Who assigns a repair job to a technician? (HOW_WE_WORK says the pages disagree.)
7. Who covers the night phone Monday to Thursday? (people.json lists Marek Fri–Sun only.)
8. Is your preferred channel for case updates Slack? (The interview audio is unclear at this point.)
9. Do you keep apartment history (earlier faults) in one place today? (Her answer in the interview is unclear.)
10. Would you want a "this happened 5 times → new playbook card" suggestion? (We proposed it; her answer is not audible.)

---

## Appendix A — Hackathon rules, line by line

| Requirement (hackathon page) | How we meet it |
|---|---|
| Submit by Sun 14:00; one submission per team | Submit at 13:00 |
| Max 5 people | 3 |
| Min. 4 partner technologies (listed under Resources) | 6: Gemini, ClickHouse, Gradium, Vonage, Tavily, Aikido |
| Project created at this hackathon | New repo, first commit Sat |
| 2-minute video demo | Loom, script above |
| Detailed explanation + live walkthrough | README + `docs/demo-script.md` |
| Public GitHub repo, full source | Yes |
| README with setup and installation | Yes, with env vars and seed steps |
| Documentation of all APIs, frameworks, tools | `docs/partner-tech.md`, `docs/api.md` |
| Enough technical docs for the jury | `docs/architecture.md` |
| Stage 1: creativity + technical complexity, bonus for partner tech | Proactive engine + event sourcing + 6 partners in the core path |
| Stage 2: 5-minute live pitch to jury and audience | Appendix H |
| Competition opt-in deadline Sun 14:00 | Opt in when we submit |

## Appendix B — Arbio brief, line by line

| Brief | Our answer |
|---|---|
| "Many of these problems are simple and should be solved right away, with nobody involved" | Prevention, auto-close on field confirmation, guest voice line |
| "That person reads the whole conversation, decides which tickets are needed, writes them" | The case is drafted with evidence and child tasks |
| "Sends them to the teams… keep track of all those tickets" | Dispatch + owner chip + SLA timer |
| "The guest is still sitting in the apartment waiting" | Guest line with a time, at least every 30 min for building emergencies (HOW_WE_WORK §11) |
| "How your solution looks and feels counts as much" | One radar, one card, split-screen replay |
| "Knowledge of what to do… lives in people's heads… call it an ontology, a rule set, a playbook" | YAML playbook cards, approved by Arbio staff, grown from human resolutions |
| "Tickets… do not all have the same scope" | Reservation, unit and building scope with parent/child |
| "Things change while a ticket is open" | Replay events re-plan the case |
| "Guest should know… without hearing more than they need" | Separate guest line per case |
| "Would we use it on Monday" | Runs on their schema, sits next to Conduit and Nexus |

## Appendix C — Transcript, line by line

| Time | What she said | What we build |
|---|---|---|
| 00:15–00:45 | Some cleaning providers have a technical team; only asset management knows which. First try the cleaner who is around, to look and take pictures | Cleaner-first routing from today's cleaning plan; "has technical team" attribute (ask mentor) |
| 01:19–01:25 | Identify, log, "land in someone's inbox", act the same day, no click click from Slack | One-click dispatch, owner chip |
| 01:25–02:17 | A year building a single source of truth from heads, Excel, Notion; "like an onion" | Source-conflict rule (R2), "fix knowledge" button |
| 02:17 | *(Team, not her:)* "you don't know what you don't know" | — |
| 02:17–02:49 | Not learn from guests; trust Guest Communication humans to say knowledge is missing; validate what the guest says | Human approval on every knowledge change; "flag missing knowledge" button; guest claims checked against data |
| 02:49–03:19 | Mine reviews so the problem never occurs | Proactive radar; repeat-fault rule (R8) |
| 03:19–03:53 | *(Team idea:)* cleaners check things preventively. She: "A hundred percent", they take pictures; the gap she named is unclear | Next-guest needs on the departure cleaning job (R7) — confirm with mentor |
| 05:12–05:38 | "[Unclear] Slack" — the word before Slack is lost | Ask mentor (question 8) |
| 06:00–06:39 | Vrbo calls; "that call is recorded" — unclear who said it | Treat as UNVERIFIED |
| 07:27 | Airbnb does not give phone numbers | Layer 1 voice line is inbound only; outbound to guests stays in chat |
| 07:53–08:19 | *(Team question:)* apartment history? Her answer is unclear | Repeat-fault rule (R8) from the data; ask mentor (question 9) |
| 11:21–11:35 | Escalation goes "layer by layer"; "what happens if they don't know what to do?" | `escalate_when` on every card; failure path |
| 12:39–13:37 | She reads chats and reviews and fixes skills/prompts by hand | "Fix knowledge" button drafts the fix |
| 16:09 | *(Team pitch, her reply not audible:)* human solves → "this happened five times" → playbook | Proposed card loop; ask mentor (question 10) |
| 17:57 | "Imagine something without seeing how it works, what they allow, and what we can change" (partly unclear) | Show it working; editable cards |
| 18:22–18:56 | SOPs in Notion, added to Nexus; Conduit reads Nexus, holds only skills, persona, guardrails | We correct Nexus, not Conduit |
| 19:27 | Keeps knowledge current "by working very hard", reading reviews, close to tech and finance; prepares both bots and humans for what is coming | Contradictions surface by themselves; one approved fix reaches Conduit and the agents |
| 20:05 | Guest agent uses the guest's language; human agents EN, DE, Swahili (team in Kenya) | Drafts in two languages: guest's and agent's |
| 20:36–21:07 | Magic wish: problem reported → fixed, first contact resolution, same day | The whole product |
| 21:07–21:43 | Asset management notified by Slack + tickets; hub does not bridge; manual, days; property managers on site | Field phone loop by voice and one reply |
| 22:16 | *(Team restating:)* two technicians in Berlin | The data pack also has two in Berlin (Kowalczyk, ElektroBlitz); this says nothing about Arbio's real setup |

About a third of the audio is marked unclear. Ask the mentor if anything is missing.

## Appendix D — All 14 situations

| # | Situation | Rules / card | Next move Ticketanic proposes | Demo |
|---|---|---|---|---|
| S01 | Heating F.28, family with 2-year-old | R8, §7 (own boiler, one flat) | Kowalczyk today 16:00 (€180 is under the owner's €300 call threshold; Guest Communication limits unknown; owner out of office); no free Berlin flat tonight → hotel; unit case for boiler; Hannah arrives 1 Dec | Deep (live) |
| S02 | Late arrival, lock battery | R1, R2, §6 | Sophie changes batteries before 18:00; verify keybox code | Deep (wow) |
| S03 | Mould, child with asthma | R4, R8, §10 | No Berlin flat for 4 free before 2 Dec → hotel; Sunday pharmacy via Tavily; owner disputes → Property Management | Card |
| S04 | Cold shower, building heating | R3, R4, §11 | Building case from email `9acba215`; HV Brandl weekend line 030 23125 299 (`kne-354d3eb61abf`); notify Sarah + Daniel | Deep |
| S05 | Five friends by car | R3, R4, R6, R7 | Move Olena to 12:30; sofa bed + 5 towel sets (unit note); tell Carlos the washer is broken + Waschsalon Kanal 300 m, open until 22:00 (already in conv `d26e9ade`); garage remote is inside the flat, so tell him before he arrives by car; new door code before 1 Dec | Deep |
| S06 | Late checkout vs early check-in | R6, R7, §1, §2 | Hoffmann code expires 10:00 (`slc-4badd42310be`); Dario delayed to 12:00; smoke detector cannot take a battery → spares at Katharina (on call); Berger pet fee €40 unpaid | Card |
| S07 | Stay one more week | R5, §3 | Top 3 booked from 2 Dec (Laura); no Vienna flat free for the whole extension; split stay works: Top 3 to 2 Dec, Family 7 2–6 Dec, Top 3 6–7 Dec | Card |
| S08 | Double booking | R5, §10 | Robert (3–6 Dec) and Mei (4–7 Dec), both paid; Guest Experience runs the daily double-booking check; Guest Communication holds a replacement before anyone tells a guest (§10); Kanalblick Loft is free 2–6 Dec in the same building and fits Robert | Card |
| S09 | Internet down before a call | R2, R4, §8 | FRITZ!Box steps; provider outage via Tavily; compensation within limits | Card (knowledge fix) |
| S10 | Police, noise | R4 | Bot allowed friends against owner rule; owner + building management via Property Management; warn guests tonight | Card |
| S11 | Bed bugs | R8 | Felipe's earlier report (19 Nov); owner chooses pest control (`kne-5a470477d5d1`); Mateusz arrives Sunday, Trafik closed, Stefan off weekends → owner key handover | Card |
| S12 | Old promise | R8 | Promise 14 days overdue (made 12 Nov for "after your stay", stay ended 14 Nov); Guest Experience off on weekends; "a threat of a bad review does not change the amount" → Guest Communication offers within limits before tonight's review, above limits needs approval | Card |
| S13 | Dog | R2 | Listing "pets on request" vs Lindenhof "no pets in the whole building" (`kne-c8bca49063ac`) → say no; her policy is flexible until 7 days and she arrives in 5, so cancellation terms are a person's decision | Card |
| S14 | Questions in Italian | R7 | Draft in Italian; check cot + high chair; parking; late arrival 01:00 | Card |

## Appendix E — 14 problems no guest has reported (at 10:00)

1. Studio 11 lock battery 9% vs arrival about 23:30 (`sml-a8eb8ee4c426`, `rsv-198d6c3f0eda`).
2. Studio 11 backup code: 1937 vs 2580 (`kne-c0ef2ad3446e`, `unt-04d1cfc2733a`).
3. Daniel arrives into the front building tonight and nobody has told him about the heating (Sarah reported it, Daniel did not). Email `9acba215` planned works until about 16:00; the S04 16:10 event says heating returns on Monday.
4. Kanalblick door code changes 1 Dec to 8124# (unread email `809c7b4d`); knowledge `kne-703be3faee5d` and building `defaultCode` still 4471. Affects Carlos, Henrik, Robert, Mei, and Tim Krüger (`rsv-92fda622ad05`, Kanalblick Loft from 6 Dec).
5. Kanalblick Loft washer `out_of_order`, bot told Carlos yes.
6. Cleaning job `31295767` at 11:30, but Tomás agreed checkout 12:30 with Tobias.
7. Carlos is 5 guests; unit note: 5 towel sets, sofa bed only if more than 4 guests. Previous booking was 4 guests.
8. Double booking Kanalblick 1.2, 4–6 Dec (`rsv-e4c67947410e`, `rsv-35d51096e409`), both paid.
9. Hoffmann access code ends 10:00 (`slc-4badd42310be`); they asked to stay until 13:00.
10. Berger pet fee €40 unpaid (`rsv-a461f8854adb`); Top 7 rule: pay before arrival (`kne-9a1115fd02be`).
11. Mateusz arrives Sun 29 Nov at Stadtbahn (`rsv-640448e63676`): Trafik closed Sundays, Stefan not reachable on weekends, bed bugs in the flat.
12. Hannah arrives Loft 31 on 1 Dec (`rsv-ab1caa1e96cf`); boiler from 2009, same F.28 on 12 Nov (job `31360996`).
13. Carlos arrives by car at 15:00, but the garage remote (`ame-b5fec93e521a`) is in the kitchen drawer inside the flat; the spare is with HV Sommer on weekdays only (`kne-68cf4ec7d881`).
14. Top 7 cleaning takes 3 hours (unit note). If the Hoffmanns leave at 13:00, the flat is ready about 16:00, after the Bergers' 15:00 check-in. HOW_WE_WORK §1: an afternoon checkout only works when no guest arrives that day.

Also confirmed:
- Nobody in Guest Communication speaks Italian; Nadia Rossi (FinOps) does. Top 3 has no cot or high chair; Top 7 in the same building has a cot (`ame-3f4a62c3a35c`).
- Cleaners booked on their day off: Olena (off Wednesdays, job `31598099`) and Ana (works Thu–Mon, job `31495569`) on Wed 2 Dec.
- Rhys's "friends for dinner" chat has been unread since 26 Nov 14:00.
- All 6 Berlin flats are occupied tonight, so a move tonight is impossible for S01 or S03. Lindenhof Balcony 21 becomes free on 29 Nov (max 3 guests), but its building has no heating until Monday (S04 16:10 event).

## Appendix F — Trade-offs we chose

| Decision | Chosen | Not chosen | Why |
|---|---|---|---|
| Who decides the next move | Playbook cards | LLM decides | Predictable, explainable, Arbio approves; no model guessing on money or codes. Cost: may look hard-coded → generic rules + live mentor edit |
| Proactive vs reactive | Both; demo leads with proactive | Reactive only | Proactive is the differentiator; the 14 unread chats prove we also handle the daily work |
| Database | ClickHouse only | Postgres + ClickHouse | One store; append-only fits event sourcing and replay. Cost: no in-place updates → `argMax` for current state |
| Integrations | Replay of timed events | Live PMS / OTA | Deterministic demo; the pack gives timed events |
| Field channel | WhatsApp (Vonage) + voice | Slack only, or our own mobile app | She said property managers "don't have time to see how many notifications on Slack"; no app to build; Slack summary for the office team |
| Gemini on stage | Live, with recorded fallback | Fully cached | Gemini prize asks for Gemini in the live core path |
| Scope | 5 rules + S02 first | 8 rules, 6 screens | One working wow beats a half-working engine |
| Layer 1 scope | Narrow voice line on an open case | Full guest bot | Conduit already does guest chat and calls; we add what it cannot see |
| Depth vs breadth | 3–4 deep situations, all 14 as cards | All 14 deep | Quality on stage beats coverage |
| Small fine-tuned model | No | Distil Labs router | Not in the Resources technology list; time |

## Appendix G — What to prove on stage that it is not hard-coded

- Change Studio 11 battery from 9% to 60% → the S02 card disappears.
- Add a booking that overlaps another → a new S08-style card appears.
- Mark email `809c7b4d` as applied → the door-code card closes and knowledge updates.

## Appendix H — 5-minute finalist pitch

- **0:00–0:30 Hook.** "23:47. Daniel stands in a Berlin staircase with his suitcase, the keypad blinking red. Eleven minutes later his phone is at 8%. Everything needed to prevent this was in Arbio's data at 10:00 this morning."
- **0:30–1:00 Problem.** Her quote: "link between problem reported to problem fixed." 14 unread chats, 14 hidden problems, the bot wrong in 4 of 14 situations.
- **1:00–3:30 Live demo.** Radar → Studio 11 card → dispatch to a phone in the room → split-screen replay to 23:47 → S01 live event re-plans the case → knowledge fix approved.
- **3:30–4:15 How it works.** Every fact has a source. Cards decide, AI reads and drafts. Event store with time travel. Arbio's team approves new cards.
- **4:15–4:45 Partner tech.** Gemini reads, ClickHouse remembers, Gradium listens (and speaks, if the voice line ships), Vonage reaches and verifies, Tavily looks outside, Aikido keeps it safe.
- **4:45–5:00 Close.** "Report to fix, same day. Better: no report. Ticketanic."

**Likely jury questions:**
- *Is it hard-coded?* Rules use generic fields. Change a value live (Appendix G).
- *Conduit already does this?* Conduit agents run tasks, dispatch and check cleaning; we like it. We are the truth layer under it: we join lock data, arrival times, staffing, knowledge and the ops mailbox, catch where they disagree, and fix what Nexus says so Conduit answers right. The radar feeds Conduit.
- *You only found what Arbio planted.* The rules use generic fields. Change a value live and watch cards appear or close (Appendix G).
- *What if the AI is wrong?* The AI never decides money, codes or moves. Cards decide, humans approve, every claim links to its source.
- *How does it learn?* Human resolutions and overrides become proposed cards; a Guest Communication person approves.
- *Security?* 2FA login, door codes masked in the UI, Aikido scan, minimal guest lines.

## Appendix I — Submission checklist

- [ ] Public GitHub repo, first commit at the hackathon
- [ ] README: what it is, setup, env vars, seed data, run, demo steps
- [ ] `docs/`: architecture, partner tech (all 6, with where in the code), API, Aikido report, demo script
- [ ] 2-minute Loom
- [ ] Submission form filled, competition opt-in done before 14:00
- [ ] Demo phones allow-listed in the Vonage sandbox
- [ ] Cached responses on; backup video on the laptop
- [ ] 5-minute pitch rehearsed twice
