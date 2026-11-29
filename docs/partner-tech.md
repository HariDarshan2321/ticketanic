# Partner technologies

Six partners, each with one clear job.

| Partner | Job | Files | Task | Status |
|---|---|---|---|---|
| Gemini | Structured-output extraction (emails, chat claims, job notes, availability text); guest agent (Auto) with tools; copilot (Assist); drafts KB fixes and cards | `api/app/extract/gemini.py`, `api/app/extract/`, `api/app/agent/{guest,copilot,learn}.py` | A1, A3, A7, A8, A10, A11 | client, extraction, guest agent, copilot, KB-fix drafting done; card drafting on close (A11) not wired |
| ClickHouse | Only store. Append-only `events`, `facts`, `case_events`, `cards`, `kb_revisions`, `messages`; state at T via `argMax(value, (ts, seq))`; rules are SQL | `api/app/db/schema.sql`, `api/app/db/client.py`, `api/app/rules/*.sql` | E1, E5 | schema, client, rules R1–R4 and E9 done; R5–R8 not built |
| Gradium | Streaming STT (`wss://api.gradium.ai/api/speech/asr`) and TTS for the live call; voice notes from field staff | `api/app/integrations/gradium.py`, `api/app/routers/voice.py`, `api/app/routers/live.py` | A2, A4, A7 | token route, server STT (semantic VAD + flush) and streaming TTS done; mock without key |
| Vonage | Messages API (WhatsApp sandbox) for field tasks and replies; Verify v2 SMS for 2FA | `api/app/integrations/vonage.py`, `api/app/auth/verify.py`, `api/app/routers/{webhooks,auth}.py` | A4, A5 | done (mock without keys) |
| Tavily | Candidate hotels near a flat, provider outage search; results shown as candidates with URL | `api/app/integrations/tavily.py`, `api/app/agent/lookups.py` (copilot hotel tip) | A6 | done (mock without key) |
| Aikido | Security scanning and PR gating (Aikido PR Checks GitHub App), release gate on main | `.github/workflows/security.yml`, `docs/security.md`, `docs/aikido-report.md` | A12 | scan done 28 Nov, findings and fixes in the report; release gate job in CI |

Why this split: Gemini does the thinking, Gradium does the voice (so audio latency stays with the voice specialist), ClickHouse keeps every event so any moment can be replayed and audited, Vonage reaches field staff on the phone they already use.

## Gemini

- SDK: `google-genai==3.3.0` (official Google Gen AI Python SDK), **Interactions API** via `client.aio.interactions.create(model=, input=, store=False)`. Wrapper: `api/app/extract/gemini.py`. New AI Studio accounts are refused on classic `models/*:generateContent`, so we do not use it.
- Models: `GEMINI_MODEL=gemini-4-neon` (extraction, learning loop, copilot), `GEMINI_STREAM_MODEL=gemini-4-hydrogen` (live agent and chat replies, fastest first token), `GEMINI_FALLBACK_MODEL=gemini-3.8-flash`.
- Structured output: top-level `response_format={"type": "text", "mime_type": "application/json", "schema": Model.model_json_schema()}`, result in `output_text`, parsed back with Pydantic.
- Streaming (live agent, chat): `stream=True`, text from `step.delta` events with `delta.type == "text"`, usage from `interaction.completed`. `generation_config.thinking_level = "low"` (`GEMINI_STREAM_THINKING_LEVEL`): the lowest level Gemini 4 accepts (`low`, `medium`, `high`, `xhigh`).
- Reliability: SDK `HttpRetryOptions` backs off on 408/5xx (e.g. 503 overloaded), then one try on `GEMINI_FALLBACK_MODEL`. 429 is not retried: it raises `GeminiQuotaExceeded` ("spend cap reached").
- Usage stays small: data-pack extraction reads committed recordings first (`api/app/extract/fallbacks/`, refresh with `GEMINI_RECORD=1`); each call logs model, latency and input/output/thought token counts, never the key or guest text.
- Offline: `GEMINI_FALLBACK=1` (or `FALLBACK=true`) replays recordings only; no key or `GEMINI_MOCK=1` gives fixture answers (the live agent then uses its grounded mock). `pytest -m live` runs the golden tests against the real API (needs `GEMINI_API_KEY`).

Docs used: https://aistudio.google.com/docs/migrate-to-interactions · https://aistudio.google.com/docs/interactions-overview · https://aistudio.google.com/docs/thinking · https://aistudio.google.com/docs/get-started · https://googleapis.github.io/python-genai/

## Vonage (A4, A5)

Official Python SDK `vonage==4.10.0` (application id + private key, JWT auth).

- **WhatsApp out** `send_whatsapp(to, text, case_id=, step_id=)`: `WhatsappText` via `client.messages.send`, host `VONAGE_MESSAGES_HOST` (sandbox `messages-sandbox.nexmo.com`). Mocked while `VONAGE_MOCK=true` or keys are missing: the message is kept in memory and logged without its text.
- **Inbound** `POST /webhooks/vonage/inbound`: text `1`/`ja`/`yes` → `accept`, `2`/`nein`/`no` → `cannot`, emitted as a `field_reply` event; `audio` → download the media URL (application JWT) → `app/integrations/stt.py::transcribe(bytes, language)` → `field_voice` event with the transcript. The reply is tied to the last task sent to that number.
- **Signatures**: every webhook must carry `Authorization: Bearer <JWT>` signed HS256 with `VONAGE_SIGNATURE_SECRET`; we also compare `payload_hash` with the SHA-256 of the raw body. Unsigned webhooks pass only in mock mode.
- **Verify v2** `app/auth/verify.py`: `VerifyRequest(brand, workflow=[SmsChannel(to)])` → `request_id`; `verify.check_code(request_id, code)`. Mock accepts `123456` while keys are missing.

Docs used:
- https://developer.vonage.com/en/messages/code-snippets/whatsapp/send-text
- https://developer.vonage.com/en/messages/concepts/messages-api-sandbox
- https://developer.vonage.com/en/messages/code-snippets/inbound-message
- https://developer.vonage.com/en/messages/concepts/signed-webhooks
- https://developer.vonage.com/en/getting-started/concepts/webhooks
- https://developer.vonage.com/en/messages/technical-details (JWT auth, Secure Inbound Media)
- https://developer.vonage.com/en/api/messages
- https://developer.vonage.com/en/verify/code-snippets/send-request-sms-v2
- https://developer.vonage.com/en/verify/concepts/authentication

## Tavily (A6)

Official SDK `tavily-python==0.8.5`. `search_hotels(near_address)` and `search_outage(provider, postcode)` call `TavilyClient.search(query, max_results=5, search_depth="basic", timeout=10)` and return typed `WebResult(title, url, snippet, score)`. `hotel_evidence()` labels every result "Candidate hotel: …" with its URL, because a web result is not a confirmed booking. Mock fixture results when `TAVILY_API_KEY` is empty or `FALLBACK=true`; a live error returns no results (never fixture data).

Docs used:
- https://docs.tavily.com/sdk/python/reference

## Gradium details

- **Browser token:** `GET /voice/token` calls `GET https://api.gradium.ai/api/api-keys/token` with `x-api-key` and returns the single-use `{token, expires_at}`; the browser connects with `?token=...`. One token per socket. No key → a `mock-` token. Docs: https://docs.gradium.ai/guides/browser-websockets
- **STT:** `wss://api.gradium.ai/api/speech/asr`, `setup` with `input_format` (`pcm_16000` from the browser) and required `json_config.language` (`en|de|fr|es|pt`, else `any`), then base64 `audio` frames (80 ms). Server sends `ready`, `text`, `end_text`, `step` (semantic VAD every 80 ms), `flushed`. End of turn: 3 steps with `inactivity_prob > 0.5` on the longest horizon → `flush` → turn ends on `flushed`. Docs: https://docs.gradium.ai/api-reference/endpoint/stt-websocket, https://docs.gradium.ai/guides/recipes/turn-taking
- **TTS:** `wss://api.gradium.ai/api/speech/tts`, `setup` with `voice_id` and `output_format: pcm`, then one `text` message per guarded sentence, `<flush>` after the first sentence and at the end, then `end_of_stream`; `audio` chunks (base64) stream back and go to the browser as `agent_audio`. Docs: https://docs.gradium.ai/api-reference/endpoint/tts-websocket, https://docs.gradium.ai/guides/recipes/llm-to-tts
- **Config:** `GRADIUM_API_KEY` (server only), `GRADIUM_VOICE_ID`, `GRADIUM_VOICE_IDS` (JSON map per language), `GRADIUM_STT_DELAY_IN_FRAMES`. `FALLBACK=true` forces mocks.
- Pattern from Gradium's open-source gradbot (https://github.com/gradium-ai/gradbot): VAD-driven turn taking, barge-in stops TTS, LLM stays swappable.

## Integrations (channels and language)

| Channel | Audience | Config | Off when |
|---|---|---|---|
| WhatsApp (Vonage) | field team, text in their language (en, de, sw; English fallback) | `VONAGE_*`, `DISPATCH_PHONES` | `VONAGE_MOCK=true` |
| Slack incoming webhook | ops team, Block Kit card with a link to the case | `SLACK_WEBHOOK_URL` | empty |
| Signed HTTPS webhook (ticket hub, Teams, Zapier) | any system | `OUTBOUND_WEBHOOK_URL`, `OUTBOUND_WEBHOOK_SECRET` | empty |

Slack and the webhook fire on case opened (urgent/high), escalated and closed. Both need `https://`, time out after 3 s, log failures without the payload and never block the case flow. The webhook body is JSON; `X-Ticketanic-Signature: sha256=<hex>` is HMAC-SHA256 of the raw body with the secret. Door codes are masked. Email is not built (no mail provider in the stack).

Staff see the guest's last message with an English translation ("Translated from <language>") via Gemini; English messages are not translated, and without Gemini or a recording the original shows alone.
