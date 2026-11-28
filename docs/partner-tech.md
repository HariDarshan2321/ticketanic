# Partner technologies

Six partners, each with one clear job. "Planned" means the task is assigned and the integration point exists, but the code is not in yet.

| Partner | Job | Files | Task | Status |
|---|---|---|---|---|
| Gemini | Structured-output extraction (emails, chat claims, job notes, availability text); guest agent (Auto) with tools; copilot (Assist); drafts KB fixes and cards | `api/app/extract/gemini.py`, `api/app/extract/`, `api/app/agent/{guest,copilot,learn}.py` | A1, A3, A7, A8, A10, A11 | client, extraction, learning done; agent planned |
| ClickHouse | Only store. Append-only `events`, `facts`, `case_events`, `cards`, `kb_revisions`, `messages`; state at T via `argMax(value, (ts, seq))`; rules are SQL | `api/app/db/schema.sql`, `api/app/db/client.py`, `api/app/rules/*.sql` | E1, E5 | schema + client done; rules planned |
| Gradium | Streaming STT (`wss://api.gradium.ai/api/speech/asr`) and TTS for the live call; voice notes from field staff | `api/app/integrations/gradium.py`, `api/app/routers/voice.py`, `api/app/routers/live.py` | A2, A4, A7 | token route stubbed; client planned |
| Vonage | Messages API (WhatsApp sandbox) for field tasks and replies; Verify v2 SMS for 2FA | `api/app/integrations/vonage.py`, `api/app/auth/verify.py`, `api/app/routers/{webhooks,auth}.py` | A4, A5 | routes stubbed; client planned |
| Tavily | Candidate hotels near a flat, provider outage search; results stored as evidence with URL | `api/app/integrations/tavily.py` | A6 | planned |
| Aikido | Security scanning and PR gating (Aikido PR Checks GitHub App), release gate on main | `.github/workflows/security.yml`, `docs/security.md`, `docs/aikido-report.md` (A12) | A12 | CI job in place; app install is a one-time manual step |

Why this split: Gemini does the thinking, Gradium does the voice (so audio latency stays with the voice specialist), ClickHouse keeps every event so any moment can be replayed and audited, Vonage reaches field staff on the phone they already use.

## Gemini

- SDK: `google-genai==3.3.0` (official Google Gen AI Python SDK), async via `client.aio.models.generate_content` / `generate_content_stream`. Wrapper: `api/app/extract/gemini.py`.
- Structured output: `response_mime_type="application/json"` + `response_json_schema=Model.model_json_schema()`, parsed back with Pydantic.
- Reliability: SDK `HttpRetryOptions` backs off on 408/5xx (e.g. 503 overloaded), then one try on `GEMINI_FALLBACK_MODEL`. 429 is not retried: it raises `GeminiQuotaExceeded` ("spend cap reached").
- Usage stays small: data-pack extraction reads committed recordings first (`api/app/extract/fallbacks/`, refresh with `GEMINI_RECORD=1`); each call logs model, latency and token counts, never the key or guest text.
- Offline: `GEMINI_FALLBACK=1` (or `FALLBACK=true`) replays recordings only; no key or `GEMINI_MOCK=1` gives fixture answers. `pytest -m live` runs the golden tests against the real API.
- Model note: `gemini-2.5-flash` is limited to existing users and routes to `gemini-3.5-flash-lite` from 1 Dec 2026 (models page).

Docs used: https://ai.google.dev/gemini-api/docs/structured-output · https://googleapis.github.io/python-genai/ · https://ai.google.dev/gemini-api/docs/troubleshooting · https://ai.google.dev/gemini-api/docs/models
