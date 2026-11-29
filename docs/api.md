# API

Run `make dev` and open **http://localhost:8000/docs** for the live OpenAPI UI. The schema is also committed at [`docs/openapi.json`](openapi.json) (regenerate with `make openapi`; a test fails if it drifts). Request/response models: [`api/app/contracts/api.py`](../api/app/contracts/api.py).

**Auth:** every route except `/health`, `/chat/*`, `/auth/login|verify|logout`, `/webhooks/vonage/*` (signed), `/g/{token}/*` (signed link) and guest `/live` needs the staff session cookie, else `401`. See [security.md](security.md).

While `USE_FIXTURES=true` (local default) routes serve data from `api/app/fixtures/` (copied from the Arbio pack, codes masked). The deployed API runs `USE_FIXTURES=false`.

| Method | Path | Area | Response | Purpose |
|---|---|---|---|---|
| GET | `/health` | - | `Health` | liveness, fixture mode |
| POST | `/auth/login` | A5 | `LoginResponse` | password → starts Vonage Verify, returns `request_id` |
| POST | `/auth/verify` | A5 | `VerifyResponse` | code → session cookie (fixture code `123456` only in fixture mode with Vonage mocked) |
| GET | `/auth/me` | A5 | `SessionUser` | the logged-in user |
| POST | `/auth/logout` | A5 | `LogoutResponse` | clears the session cookie |
| POST | `/auth/live-ticket` | A5 | `LiveTicket` | 60 s ticket for the staff `/live` WebSocket |
| GET | `/radar?t=` | E11 | `RadarResponse` | open cases at time t, `above` and `below` lanes |
| GET | `/cases/{id}?t=` | E11 | `Case` | full case with evidence and history |
| POST | `/cases/{id}/dispatch` | E7/A4 | `DispatchResponse` | send current step to the owner by WhatsApp |
| POST | `/cases/{id}/escalate` | E8 | `Case` | manual "does not answer" |
| POST | `/cases/{id}/close` | E7 | `Case` | close as `prevented` or `closed` |
| GET | `/sources/{file}/{id}` | E11 | `SourceRecord` | raw record behind an evidence chip |
| POST | `/input` | E10 | `InputResponse` | staff live input: guest message, device value, booking, note |
| GET/POST | `/replay` | E4 | `ReplayState` | clock; `{t}` jump, `{play}`, `{fire: event_id}` |
| GET | `/kb?status=pending` | A10 | `KBFix[]` | pending knowledge fixes (current vs proposed) |
| POST | `/kb/{entry_id}/approve` | A10 | `KBRevision` | approve / edit / reject |
| GET | `/cards?status=` | A11 | `CardRecord[]` | playbook cards and drafts |
| POST | `/cards/{card_id}/approve` | A11 | `CardRecord` | approve / edit / reject |
| POST | `/chat/{reservation_id}` | A7 | `ChatResponse` | guest chat → agent reply (+ handover, guardrail flags) |
| GET | `/voice/token` | A2 | `VoiceToken` | short-lived Gradium token for the browser |
| WS | `/live/{reservation_id}` | A7/A8 | `LiveServerMessage` | transcript in (`LiveClientMessage`), Auto replies / Assist `LiveTip`s out |
| POST | `/ops/assistant` | ops | `OpsTurnResponse` | staff text turn with the ops assistant: reply, tool calls, pending write |
| WS | `/ops/assistant/live?ticket=&conversation_id=` | ops | `OpsLiveServerMessage` | same assistant by voice: PCM frames as `/live` in, `turn` + Gradium `audio` out; `OpsLiveClientMessage` `text`/`confirm`/`cancel` |
| POST | `/guest-links/{reservation_id}` | guest | `GuestLink` | staff: mint a signed guest link |
| GET | `/g/{token}` | guest | `GuestStay` | guest stay view |
| POST | `/g/{token}/report` | guest | `GuestReportResponse` | guest problem report, optional photo (multipart) |
| GET | `/g/{token}/cases/{case_id}` | guest | `GuestCaseStatus` | status of a case from the report |
| GET | `/guest-photos/{photo_id}` | guest | image | staff: photo from a report |
| GET | `/briefs/night` | creative | `NightBrief` | spoken night handover brief |
| GET | `/metrics/truth` | creative | `TruthMeter` | bot answers vs data |
| GET | `/ops/metrics` | E12 | `OpsMetrics` | case flow numbers and a read-only ClickHouse panel |
| POST | `/webhooks/vonage/inbound` | A4 | `WebhookAck` | WhatsApp replies ("1", "2", voice notes) from a number with a pending task; any other sender gets a handover case "Unknown sender via WhatsApp", no reply |
| POST | `/channels/inbound` | A4 | `ChannelReply` | guest message from a platform relay, HMAC-signed (`X-Ticketanic-Signature: sha256=<hex>` over the raw body, key `CHANNEL_WEBHOOK_SECRET`; unsigned or no secret: `401`) |
| POST | `/webhooks/vonage/status` | A4 | `WebhookAck` | delivery status |

`/channels/inbound` body: `{channel, external_thread_id, reservation_id?, guest_name?, text, sent_at?}`. `reservation_id` is our id or the platform booking reference (`channelReservationId` / `externalId` in the data pack, same platform); a thread seen before needs no reference. A match runs the guest agent (same guardrails and resolve-or-handover) and returns `{reply_text, handover, case_id}` for the relay to post back; no match opens one "Unknown sender" case and returns a generic request for the booking reference. The case shows the channel ("Airbnb", "Booking.com") on each guest message. Airbnb/Booking connect via their messaging APIs or a relay (e.g. channel manager) to this endpoint — not connected in the demo.

WebSocket message schemas (`LiveClientMessage`, `LiveServerMessage`, `LiveTip`) are published under `components.schemas` in the OpenAPI document so the web types include them.

## Frameworks and tools
| Tool | Version | Use | Docs |
|---|---|---|---|
| FastAPI | 0.162.7 | HTTP + WebSocket API, OpenAPI | https://fastapi.tiangolo.com |
| Pydantic | 2.14.3 | contracts, validation | https://docs.pydantic.dev |
| pydantic-settings | 2.16.3 | `.env` settings | https://docs.pydantic.dev/latest/concepts/pydantic_settings/ |
| clickhouse-connect | 1.12.0 | ClickHouse client | https://clickhouse.com/docs/integrations/python |
| uv | 0.11.28 | Python deps + lockfile | https://docs.astral.sh/uv/ |
| ruff / pytest | 0.17.5 / 9.2.0 | lint, format, tests | https://docs.astral.sh/ruff/ |
| Next.js | 16.4.6 | web app (App Router) | https://nextjs.org/docs |
| React | 19.3.1 | UI | https://react.dev |
| Tailwind CSS | 4.3.5 | styling | https://tailwindcss.com/docs |
| openapi-typescript / openapi-fetch | 7.13.0 / 0.17.0 | typed client from OpenAPI | https://openapi-ts.dev |

## Live call WebSocket (`/live/{reservation_id}`)

One stream, two modes. **Auto**: the guest agent answers (Layer 1). **Assist**: a human speaks and the copilot pushes tips (Layer 2). Either side can switch mid-call; the agent switches to Assist itself on a handover.

**Query parameters:** `mode=auto|assist` (default `auto`), `lang` (guest language `en|de|fr|es|pt`; default from the reservation), `agent_lang` (staff language for tip translations, default `de`), `audio` (Gradium input format of binary frames, default `pcm_16000`), `tts=server|client` (default `server` when `GRADIUM_API_KEY` is set, else `client`), `ticket` (staff ticket from `/auth/live-ticket`; needed for `mode=assist` and for tips; a bad ticket closes the socket with 1008).

**Client → server**
| Frame | Meaning |
|---|---|
| binary | Raw mic audio, 16-bit mono PCM at the `audio` rate, ~80 ms per frame (1280 samples at 16 kHz). The server streams it to Gradium STT and detects end of turn with semantic VAD + `flush`. Needs `GRADIUM_API_KEY`. |
| `{"type":"transcript_partial","text":"..."}` | Growing guest transcript (if the client runs STT itself). The first one starts the context prefetch. |
| `{"type":"transcript_final","text":"..."}` | End of the guest's turn. Auto: the agent answers. Assist: tips refresh at once. |
| `{"type":"set_mode","mode":"auto"\|"assist"}` | Handover switch. |

**Server → client** (fields not set are omitted)
| `type` | Fields | Meaning |
|---|---|---|
| `mode` | `mode` | Current mode; sent on connect and after every switch. |
| `transcript_partial` | `text` | Guest words so far in this turn. |
| `transcript` | `text` | Final guest turn. |
| `agent_text` | `text`, `latency_ms` (first sentence only) | One guarded sentence of the agent's answer, as soon as it is ready. |
| `agent_audio` | `audio` (base64 PCM16 mono), `sample_rate`, `latency_ms` (first chunk only) | Gradium TTS audio for the sentences above (server TTS only). With client TTS, speak `agent_text`. |
| `agent_reply` | `text` | Whole answer, after the last sentence. |
| `handover` | `text` | Summary for the human; followed by `mode: assist`. |
| `tip` | `tip` (`LiveTip`) | Assist tip: `fact`, `card`, `warning`, `lookup`, `next_sentence` (guest language, `translation` in `agent_lang`). Debounced 1 s on partials; each tip is sent once. |
| `error` | `text` | Non-fatal problem (invalid message, no STT key, TTS failed). |

All server messages are the `LiveServerMessage` contract (`api/app/contracts/live.py`).

**Guardrails** run on every sentence before it is sent or spoken: no door/keybox codes (known values, code-like digit runs, masked codes), no money amounts or refund/discount wording, no promises, no clock times that are not in the case or reservation. A money/move/hotel request, a money answer, an LLM `HANDOVER:` reply, an LLM error or an answer with no safe sentence ends in a handover.

**Latency ("guest stopped → first agent words").** Measured from the last guest word received (last `transcript_partial` or STT `text`) to the first guarded `agent_text` (and to the first `agent_audio` chunk). Both values arrive as `latency_ms` on those messages and are logged by `ticketanic.live`. Target about 1 s. How to measure: run `make dev`, open `http://localhost:8000/voice/test`, connect, speak or send a turn, read `[first words … ms]` / `[first audio … ms]`. With mocks it is ~1 ms; with keys it is Gemini time-to-first-sentence plus Gradium TTS time-to-first-audio (Gradium quotes < 300 ms). The prefetch starts on the first partial, so case/KB loading is off the critical path. With server STT, Gradium text lags speech by `delay_in_frames` × 80 ms (default 10 = 0.8 s) and end of turn needs 3 quiet VAD steps (0.24 s); lower `GRADIUM_STT_DELAY_IN_FRAMES` (7-55) to trade accuracy for speed.

`POST /chat/{reservation_id}` uses the same guest agent without audio; history is kept per reservation in memory.

## Ops assistant (`/ops/assistant`)

Staff ask about cases and command actions by text or voice. Gemini function calling (Interactions API, `GEMINI_STREAM_MODEL`; neon measured ~6 s per tool round trip, hydrogen ~1.3-3 s). Read tools: `list_cases`, `get_case`, `who_is_on_call`, `search_kb`. Write tools: `assign_owner`, `dispatch`, `escalate`, `add_note`, `close_case`, `approve_kb_fix`.

Enforced in code (`api/app/agent/ops.py`, `ops_tools.py`, tests in `api/tests/agent/test_ops.py`): a write never runs on the model's call; it becomes `pending` and runs only after the staff member says yes (or sends `confirm: true`); anything else cancels it. Writes only target ids a tool returned in this conversation (or the open case page). Every write is a case event with actor `<staff name> via ops assistant`. Replies and tool results pass `mask_text`; case ids no tool returned are removed. Without a Gemini key a scripted planner answers (CI).
