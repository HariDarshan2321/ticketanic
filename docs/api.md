# API

Run `make dev` and open **http://localhost:8000/docs** for the live OpenAPI UI. The schema is also committed at [`docs/openapi.json`](openapi.json) (regenerate with `make openapi`; a test fails if it drifts). Request/response models: [`api/app/contracts/api.py`](../api/app/contracts/api.py).

While `USE_FIXTURES=true` every route serves data from `api/app/fixtures/` (copied from the Arbio pack, codes masked). With `USE_FIXTURES=false` a route that is not implemented yet answers `501`.

| Method | Path | Area | Response | Purpose |
|---|---|---|---|---|
| GET | `/health` | - | `Health` | liveness, fixture mode |
| POST | `/auth/login` | A5 | `LoginResponse` | password → starts Vonage Verify, returns `request_id` |
| POST | `/auth/verify` | A5 | `VerifyResponse` | code → session cookie (fixture code `123456`) |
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
| POST | `/webhooks/vonage/inbound` | A4 | `WebhookAck` | WhatsApp replies ("1", "2", voice notes) |
| POST | `/webhooks/vonage/status` | A4 | `WebhookAck` | delivery status |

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
