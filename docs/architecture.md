# Architecture

One FastAPI process, one ClickHouse database, one Next.js app. Every change is an appended row; current state is computed, never updated in place. Decisions: [adr/](adr/).

## 1. System context
```mermaid
flowchart LR
  Guest((Guest)) -- chat / voice --> T[Ticketanic]
  Staff((Guest Communication staff)) -- radar, approvals, Assist --> T
  Field((Field person)) -- WhatsApp reply, voice note --> T
  Pack[(Arbio data pack JSON)] --> T
  T --> Gemini
  T --> Gradium
  T --> Vonage
  T --> Tavily
```
Three humans, one system. The guest talks to the agent, staff decide, the field person acts from the phone they already use. The data pack stands in for the operator's systems.

## 2. Containers
```mermaid
flowchart TB
  subgraph GCP[Google Cloud]
    CR[Cloud Run: FastAPI, 1 always-on instance]
    SM[Secret Manager]
  end
  Web[Next.js web] -- REST /api rewrite, WebSocket /live --> CR
  SM -- keys at deploy --> CR
  CR -- SQL, append-only --> CH[(ClickHouse Cloud)]
  CR -- Interactions API --> GM[Gemini 4 Neon / Hydrogen]
  CR -- STT/TTS WebSockets --> GR[Gradium]
  CR -- Messages, Verify v2 --> VO[Vonage]
  VO -- signed webhooks --> CR
  CR -- search --> TV[Tavily]
```
One process keeps the WebSocket, replay clock and in-memory stores together (trade-off in [ADR 0007](adr/0007-secret-manager-single-instance.md)). Keys never reach the browser: Gradium gets single-use tokens from `/voice/token`. The live API runs real mode (`USE_FIXTURES=false`): `scripts/deploy-api.sh` ships the data pack in the image and `lifespan` in `api/app/main.py` warms the engine at boot.

## 3. Live call (one stream, two modes)
```mermaid
sequenceDiagram
  participant B as Browser
  participant API as /live/{reservation}
  participant GR as Gradium
  participant GM as Gemini Hydrogen
  B->>API: PCM frames (or transcript events)
  API->>GR: STT stream
  GR-->>API: partial text
  API->>API: first partial: prefetch cases + approved KB
  GR-->>API: 3 quiet VAD steps -> flush -> turn end
  alt Auto
    API->>GM: stream reply (data in system prompt)
    GM-->>API: tokens -> whole sentences
    API->>API: guardrails per sentence (code, money, promise, time)
    API->>GR: TTS sentence by sentence
    GR-->>B: agent_audio (+ agent_text, latency_ms)
  else Assist
    API-->>B: tip messages, debounced 1 s while the guest talks
  end
  Note over API: money / move / hotel / no safe answer -> handover -> Assist
```
Context loads on the first words, so it is off the critical path. Sentences go to TTS as soon as they pass the guardrails. Three new words while the agent speaks cancel the reply (barge-in). Code: `api/app/routers/live.py`, `api/app/agent/guest.py`, `api/app/agent/copilot.py`.

## 4. Event sourcing and data model
```mermaid
erDiagram
  events { DateTime64 ts  UInt64 seq  String kind  Array entity_ids  String payload  String source_file  String source_id  String actor }
  facts { String entity_id  String attribute  String value  DateTime64 ts  UInt64 seq  String source_file  Float32 confidence }
  case_events { String case_id  DateTime64 ts  UInt64 seq  String type  String data  String actor }
  cards { String card_id  UInt32 version  String yaml  String status  String approved_by }
  kb_revisions { String entry_id  UInt32 revision  String body  String status  String approved_by  Array evidence }
  messages { String conversation_id  String reservation_id  String sender  String channel  String text }
  events ||--o{ facts : "derive / extract"
  facts ||--o{ case_events : "rule hits"
  cards ||--o{ case_events : "steps, owner"
```
All six tables are `MergeTree`, insert only ([`schema.sql`](../api/app/db/schema.sql)). The value of a fact at T is `argMax(value, (ts, seq))` over rows with `ts <= T` (`FACTS_AT_SQL`, `api/app/db/client.py`); `seq` breaks ties. A case is the fold of its `case_events` (`fold` in `api/app/engine/cases.py`), so replay to any time is a query, and rewind needs no deletes.

## 5. Learning loop
```mermaid
sequenceDiagram
  participant R as Rule / closed case
  participant L as learn.py
  participant GM as Gemini Neon
  participant S as Staff (named)
  participant A as Guest agent
  R->>L: StaleHit (facts + evidence)
  L->>L: reject guest-claim sources
  L->>GM: draft corrected KB text / card
  GM-->>L: draft
  L->>L: store as pending (new row)
  S->>L: approve / edit / reject, approver name required
  L->>L: append approved row
  A->>L: next turn: latest approved revision
```
AI drafts, a named human decides, the agent reads the result on the next turn. Evidence from `conversations.json` or `messages` raises `GuestClaimError`. Drafts are stored in memory; a stale-KB rule hit and a case closed without a card draft automatically (`api/app/engine/learning.py`). Code: `api/app/agent/learn.py`, `api/app/agent/kb_store.py`.

## 6. Field loop
```mermaid
sequenceDiagram
  participant E as Case step
  participant V as Vonage
  participant P as Field phone
  participant W as /webhooks/vonage/inbound
  participant G as Gradium STT
  E->>V: send_whatsapp(task) via POST /cases/{id}/dispatch
  V->>P: WhatsApp
  P->>V: "1" or voice note
  V->>W: signed JWT + payload_hash
  W->>W: verify signature
  alt text
    W->>W: field_reply event (accept / cannot)
  else audio
    W->>G: download (app JWT) -> transcribe in background
    G-->>W: transcript -> field_voice event
  end
```
The field person needs no app: one digit or a voice note. The reply links to the last task sent to that number. Voice notes run in a background task so Vonage gets a fast 200. In ClickHouse mode the replay clock drains these events into the case engine (`apply_field_event`): "1" accepts the step, a voice note marks steps done, and all steps done closes the case with the card's `close_as`. Real sends go only to numbers in `DISPATCH_PHONES`; other names are mocked. Code: `api/app/integrations/vonage.py`, `api/app/routers/webhooks.py`, `api/app/engine/actions.py`.
