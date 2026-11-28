# Partner technologies

Six partners, each with one clear job. "Planned" means the task is assigned and the integration point exists, but the code is not in yet.

| Partner | Job | Files | Task | Status |
|---|---|---|---|---|
| Gemini | Structured-output extraction (emails, chat claims, job notes, availability text); guest agent (Auto) with tools; copilot (Assist); drafts KB fixes and cards | `api/app/extract/gemini.py`, `api/app/extract/`, `api/app/agent/{guest,copilot,learn}.py` | A1, A3, A7, A8, A10, A11 | planned |
| ClickHouse | Only store. Append-only `events`, `facts`, `case_events`, `cards`, `kb_revisions`, `messages`; state at T via `argMax(value, (ts, seq))`; rules are SQL | `api/app/db/schema.sql`, `api/app/db/client.py`, `api/app/rules/*.sql` | E1, E5 | schema + client done; rules planned |
| Gradium | Streaming STT (`wss://api.gradium.ai/api/speech/asr`) and TTS for the live call; voice notes from field staff | `api/app/integrations/gradium.py`, `api/app/routers/voice.py`, `api/app/routers/live.py` | A2, A4, A7 | token route, server STT (semantic VAD + flush) and streaming TTS done; mock without key |
| Vonage | Messages API (WhatsApp sandbox) for field tasks and replies; Verify v2 SMS for 2FA | `api/app/integrations/vonage.py`, `api/app/auth/verify.py`, `api/app/routers/{webhooks,auth}.py` | A4, A5 | routes stubbed; client planned |
| Tavily | Candidate hotels near a flat, provider outage search; results stored as evidence with URL | `api/app/integrations/tavily.py` | A6 | planned |
| Aikido | Security scanning and PR gating (Aikido PR Checks GitHub App), release gate on main | `.github/workflows/security.yml`, `docs/security.md`, `docs/aikido-report.md` (A12) | A12 | CI job in place; app install is a one-time manual step |

Why this split: Gemini does the thinking, Gradium does the voice (so audio latency stays with the voice specialist), ClickHouse keeps every event so any moment can be replayed and audited, Vonage reaches field staff on the phone they already use.

## Gradium details

- **Browser token:** `GET /voice/token` calls `GET https://api.gradium.ai/api/api-keys/token` with `x-api-key` and returns the single-use `{token, expires_at}`; the browser connects with `?token=...`. One token per socket. No key → a `mock-` token. Docs: https://docs.gradium.ai/guides/browser-websockets
- **STT:** `wss://api.gradium.ai/api/speech/asr`, `setup` with `input_format` (`pcm_16000` from the browser) and required `json_config.language` (`en|de|fr|es|pt`, else `any`), then base64 `audio` frames (80 ms). Server sends `ready`, `text`, `end_text`, `step` (semantic VAD every 80 ms), `flushed`. End of turn: 3 steps with `inactivity_prob > 0.5` on the longest horizon → `flush` → turn ends on `flushed`. Docs: https://docs.gradium.ai/api-reference/endpoint/stt-websocket, https://docs.gradium.ai/guides/recipes/turn-taking
- **TTS:** `wss://api.gradium.ai/api/speech/tts`, `setup` with `voice_id` and `output_format: pcm`, then one `text` message per guarded sentence, `<flush>` after the first sentence and at the end, then `end_of_stream`; `audio` chunks (base64) stream back and go to the browser as `agent_audio`. Docs: https://docs.gradium.ai/api-reference/endpoint/tts-websocket, https://docs.gradium.ai/guides/recipes/llm-to-tts
- **Config:** `GRADIUM_API_KEY` (server only), `GRADIUM_VOICE_ID`, `GRADIUM_VOICE_IDS` (JSON map per language), `GRADIUM_STT_DELAY_IN_FRAMES`. `FALLBACK=true` forces mocks.
- Pattern from Gradium's open-source gradbot (https://github.com/gradium-ai/gradbot): VAD-driven turn taking, barge-in stops TTS, LLM stays swappable.
