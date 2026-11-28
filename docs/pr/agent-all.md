# agent/all: AI + integrations in one branch (A1-A8, A10, A11)

This branch merges the three finished AI + integrations branches on top of `main` and connects them:

- `agent/integrations`: Vonage WhatsApp and the signed inbound webhook (A4), Verify v2 login (A5), Tavily (A6).
- `agent/gemini-learning`: Gemini client (A1), extraction (A3), learning loop with the `/kb` and `/cards` routers (A10, A11).
- `agent/live-call`: Gradium (A2), guest agent Auto (A7), copilot Assist (A8), the `/live` WebSocket and `/chat`.

## What each part does

| Part | Files | What it does |
|---|---|---|
| Gemini client (A1) | `api/app/extract/gemini.py` | Uses the **Interactions API** (`client.aio.interactions.create`). New AI Studio accounts get a refusal from classic `generateContent`. Structured output uses `response_format` (JSON schema from Pydantic). Streaming reads `step.delta` text events. Primary model `gemini-3.8-flash`. After the SDK retries on 5xx, the client tries `gemini-3.5-flash` once. A 429 stops at once with `GeminiQuotaExceeded`. `store=False` keeps guest text off the server. |
| Extraction (A3) | `api/app/extract/` | Emails, chat claims, job notes and availability text go to typed facts. The data pack uses committed recordings first. |
| Learning loop (A10, A11) | `api/app/agent/learn.py`, routers `kb`, `cards` | Gemini drafts KB fixes and cards. A fix or card goes live only after a named person approves it. |
| Gradium (A2) | `api/app/integrations/gradium.py`, `routers/voice.py` | Short-lived browser token, server STT with semantic VAD + flush, streaming TTS. |
| Guest agent, copilot (A7, A8) | `api/app/agent/{guest,copilot,llm}.py`, `routers/{live,chat}.py` | One live stream with two modes (Auto, Assist). The guardrails in code check each sentence before it is sent or spoken. |
| Vonage (A4, A5) | `api/app/integrations/vonage.py`, `api/app/auth/` | WhatsApp out. The inbound webhook (signed JWT + payload hash) takes text replies `1`/`2` and voice notes. Login is password + Verify SMS code. |
| Tavily (A6) | `api/app/integrations/tavily.py` | "Candidate hotels" and provider outage search. Each result is evidence with a URL. |

### Integration work in this branch
- **Live agent → real Gemini.** `GeminiLLM` in `api/app/agent/llm.py` implements the live-call LLM protocol on `GeminiClient.stream_text(prompt, *, key, system)`. The live-call branch expected a module-level `stream_text(prompt, *, system)`, so it always fell back to the mock before this change. When Gemini is not live (no key, `FALLBACK`, `GEMINI_FALLBACK` or `GEMINI_MOCK`), `default_llm()` returns the grounded offline mock.
- **Latency.** Streamed agent replies send `generation_config.thinking_level="low"` (`GEMINI_STREAM_THINKING_LEVEL`). That is the lowest level that `gemini-3.8-flash` accepts; `minimal` is not supported on that model ([thinking docs](https://aistudio.google.com/docs/thinking)). Extraction keeps the model default.
- **WhatsApp voice notes → Gradium STT.** `app/integrations/stt.py::transcribe` sends the Ogg/Opus file to Gradium (`input_format: "opus"`) when a Gradium key is set. Without a key, or in Vonage mock mode, it returns the fixed mock transcript. If the live STT call fails, it returns an empty transcript and **never** the mock text, because the mock text would read as a real "done" from the field.
- **Dependencies.** `api/pyproject.toml` is the union of all three branches, with exact pins. `uv.lock` was generated again with `uv lock` (`exclude-newer = 2026-11-14` kept). The pinned `google-genai==3.3.0` already has `client.interactions`, so no package bump was needed.
- **Settings.** `GEMINI_MODEL=gemini-3.8-flash`, `GEMINI_FALLBACK_MODEL=gemini-3.5-flash`, `GEMINI_STREAM_THINKING_LEVEL=low` in `api/app/settings.py`, `.env.example` and `docs/partner-tech.md`.

## Contract commit to review (engine + web)

Commit **`contracts: live stream message types and fields, optional VoiceToken.mocked`** has only these changes:
- `LiveServerMessage.type` adds `transcript_partial`, `agent_text`, `agent_audio`, `error`. There are new optional fields `audio` (base64 PCM16 mono), `sample_rate` and `latency_ms`.
- `VoiceToken.mocked: bool = False`.
- `docs/openapi.json` and `web/src/lib/api-types.ts` regenerated with `make openapi`.

The next commit removes the `LiveOut` superset in `routers/live.py`. The router now validates every message against `LiveServerMessage`.

## How to test in mock mode (no keys)

```bash
make setup          # .env from .env.example: all keys empty, VONAGE_MOCK=true
make lint && make test
make dev
```
- Live call: open `http://localhost:8000/voice/test`, connect, send a turn. The grounded mock answers. Mock latency is about 1 ms.
- Chat: `POST /chat/{reservation_id}` with a guest message.
- Login: `STAFF_USERNAME` from `.env`. An empty `STAFF_PASSWORD_HASH` works only while `USE_FIXTURES=true`. The mock 2FA code is `123456`.
- WhatsApp: with `VONAGE_MOCK=true`, the sender keeps messages in memory and logs them without their text. The inbound webhook accepts unsigned calls only in mock mode.
- KB and cards: `GET /kb?status=pending`, `POST /kb/{id}/approve`, `GET /cards?status=draft`.

## What needs keys

| Key | Turns on |
|---|---|
| `GEMINI_API_KEY` | Live Gemini (Interactions API) for extraction, agent, copilot and learning drafts |
| `GRADIUM_API_KEY` (+ `GRADIUM_VOICE_ID`) | Real browser token, server STT/TTS, voice-note transcripts |
| `VONAGE_APPLICATION_ID`, `VONAGE_PRIVATE_KEY_PATH`, `VONAGE_SIGNATURE_SECRET`, `VONAGE_WHATSAPP_SANDBOX_NUMBER`, `VONAGE_MOCK=false` | Real WhatsApp sending and verified webhooks |
| `STAFF_PASSWORD_HASH`, `STAFF_PHONE` + Vonage keys | Real Verify SMS login |
| `TAVILY_API_KEY` | Live hotel and outage search |

**Live tests:** `cd api && uv run pytest -m live` runs the golden extraction tests against the real Gemini API. It needs `GEMINI_API_KEY`, and `make test` does not run it. The default run never calls a real API.

## Open proposals (not in this branch, need their own `contracts/…` PR)
- `Fact.origin` field (where a fact came from: data pack, extraction, staff input).
- `kb_revisions` columns `reason` and `evidence` details for learning-loop drafts (schema.sql).
- `GET /auth/me` (current staff user and role) and `POST /auth/logout`.

## Docs used
- Gemini Interactions API: https://aistudio.google.com/docs/migrate-to-interactions, https://aistudio.google.com/docs/interactions-overview, https://aistudio.google.com/docs/thinking
- Gradium STT input formats (Ogg Opus): https://docs.gradium.ai/guides/speech-to-text
- Vonage, Tavily, Gradium live protocol: see `docs/partner-tech.md`.

https://claude.ai/code/session_016wVYRn5BgmZYm1q3dH4Yzs
