# Architecture

One FastAPI process, one ClickHouse database, one Next.js app. Everything that happens is an event; every case change is a `case_events` row; current state is computed, never updated in place.

## (a) System flow
```mermaid
flowchart LR
  subgraph Sources
    J[Data pack JSON: units, reservations, chats, emails, jobs, locks, knowledge, people]
    LI[Live input: staff form, guest chat and voice, WhatsApp replies]
  end
  J --> LD[loader: one event per record]
  LI --> IN[POST /input, /chat, /webhooks/vonage]
  LD --> GX[Gemini extraction: email_facts, message_claims, job_note_facts]
  IN --> GX
  GX --> EV[(events)]
  GX --> FA[(facts)]
  EV --> RU[rules R1..R8: SQL at time T]
  FA --> RU
  RU --> CM[card matcher: trigger_rule + match]
  CM --> CE[case engine: open, scope, split, assign, SLA due_at]
  CE --> CEV[(case_events)]
  CEV --> RAD[/radar, /cases/]
  CE --> WA[Vonage WhatsApp to the owner]
  CE --> ESC[escalation timer]
  RAD --> WEB[Next.js]
```
The replay clock feeds the timed "what can still happen" events through the same path as live input, so the demo and production share code.

## (b) Live call
```mermaid
sequenceDiagram
  participant G as Guest (browser)
  participant GR as Gradium STT/TTS
  participant API as /live/{reservation}
  participant CH as ClickHouse
  participant GM as Gemini
  participant S as Staff screen
  G->>API: GET /voice/token (short-lived)
  G->>GR: audio stream
  GR-->>API: partial transcript (~80 ms frames)
  API->>CH: prefetch on first words: open cases, KB unit→building→property→city, facts
  GR-->>API: end of turn (flush)
  alt Auto mode
    API->>GM: stream answer with tools get_case, get_kb, add_case_event, request_handover
    GM-->>API: sentences
    API->>API: guardrails (no codes, no money, no unknown times)
    API->>GR: TTS sentence by sentence
    GR-->>G: voice
  else Assist mode
    API->>GM: growing transcript (debounced ~1 s)
    GM-->>API: facts, matching card, next sentence, lookups
    API-->>S: LiveTip messages
  end
  API->>CH: guest words as guest_msg events (claims)
```
Money, moves, hotels or low confidence switch Auto → Assist (`request_handover`). Chat uses the same path without STT/TTS.

## (c) Learning loop
```mermaid
flowchart TD
  H[R2 / R3 / R4 hit: two sources disagree, email changes a fact, bot claim contradicts data] --> D[Gemini drafts corrected KB text + evidence]
  D --> P[(kb_revisions status=pending)]
  P --> A{Staff: approve / edit / reject}
  A -- approve --> N[(new revision status=approved, approved_by)]
  N --> GA[guest agent reads it on the next turn]
  C[case closed by hand with card_id = null] --> DC[Gemini drafts a card from case_events]
  DC --> CD[(cards status=draft)]
  CD --> A2{Staff approves}
  A2 --> CA[card active on the next matching hit]
```
Guest claims never become facts directly. Nothing goes live without a named approver.

## (d) Data model
```mermaid
erDiagram
  events {
    DateTime64 ts
    UInt64 seq
    String kind
    Array entity_ids
    String payload
    String source_file
    String source_id
    String actor
  }
  facts {
    String entity_type
    String entity_id
    String attribute
    String value
    DateTime64 ts
    UInt64 seq
    String source_file
    String source_id
    Float32 confidence
  }
  case_events {
    String case_id
    DateTime64 ts
    UInt64 seq
    String type
    String data
    String actor
  }
  cards {
    String card_id
    UInt32 version
    String yaml
    String status
    String approved_by
  }
  kb_revisions {
    String entry_id
    UInt32 revision
    String body
    String status
    String approved_by
    Array evidence
  }
  messages {
    String conversation_id
    String reservation_id
    String sender
    String channel
    String text
  }
  events ||--o{ facts : "extracted into"
  facts ||--o{ case_events : "rule hits open"
  cards ||--o{ case_events : "steps and owner"
  kb_revisions ||--o{ messages : "agent answers from"
```
DDL: [`api/app/db/schema.sql`](../api/app/db/schema.sql). Current value of a fact at T: `argMax(value, (ts, seq))` grouped by entity and attribute (`FACTS_AT_SQL` in `api/app/db/client.py`). Pydantic models: [`api/app/contracts/`](../api/app/contracts/).
