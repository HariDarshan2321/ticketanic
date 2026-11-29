# Security

| Area | Measure | Where | Status |
|---|---|---|---|
| Login | bcrypt password (`STAFF_PASSWORD_HASH`) + Vonage Verify v2 SMS code; HMAC-signed, http-only, SameSite=Lax session cookie (Secure on https) with expiry; `require_staff` dependency for staff routes; login and verify rate-limited per IP, per user name and per request id; refuses to run live without a hash or with the default `SESSION_SECRET` | `api/app/auth/`, `api/app/routers/auth.py` | done (A5); mock code `123456` and login without a hash work only when `USE_FIXTURES=true` and Vonage keys are missing |
| Staff routes | `require_staff` on `/radar`, `/cases`, `/sources`, `/input`, `/replay`, `/kb`, `/cards`, `/briefs`, `/metrics`, `/guest-links`, `/guest-photos`, `/ops/assistant`, `/ops/metrics`, `/voice/token`, `/auth/me`, `/auth/live-ticket`. No session → `401`. The approver name comes from the session, not the request body. Public: `/health`, `/auth/login`, `/auth/verify`, `/auth/logout`, signed `/webhooks/vonage/*`. Guest-link only (signed token for that reservation, `X-Guest-Token` header or `?token=`; else `401` / WebSocket close 1008): `/chat/{reservation}` (20/min per token, 60/min per IP; a staff session also works), guest `/live` (Auto mode, no tips; 10 calls/10 min per token, 30 per IP, close 1013), `/g/{token}/*` | `api/app/auth/session.py`, `api/app/routers/` | done |
| Cookie | The browser calls the API through the web app's `/api` rewrite, so the cookie is first-party on the web origin and SameSite=Lax works. The `/live` WebSocket goes to the API origin, so staff use a 60 s signed ticket from `/auth/live-ticket` (`?ticket=`), not the cookie | `web/next.config.ts`, `api/app/routers/live.py` | done |
| Headers | API: HSTS, `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, COOP, Permissions-Policy, CSP `default-src 'none'; frame-ancestors 'none'` (not on `/docs`). Web: same plus a CSP that allows `'self'` and the API WebSocket origin. CORS: only `WEB_ORIGIN` (comma list), credentials on, GET/POST | `api/app/headers.py`, `api/app/main.py`, `web/next.config.ts` | done |
| Secrets | Only in `.env` (gitignored); `.env.example` lists every key; `SecretStr` in settings; Gradium key stays server-side (browser gets short-lived tokens) | `.env.example`, `api/app/settings.py` | done |
| Secret scanning | gitleaks on every PR, push and nightly | `.github/workflows/security.yml` | done |
| Dependencies | Pinned versions; uv `exclude-newer` and pnpm `minimumReleaseAge` refuse releases younger than 14 days; `pip-audit` and `pnpm audit` in CI | `api/pyproject.toml`, `web/pnpm-workspace.yaml`, `security.yml` | done |
| Door codes | Masked in fixtures (test enforces); API masks codes by role (E11) | `api/tests/test_contracts.py` | fixtures done, API E11 |
| Guest agent | Guardrails in code before anything is sent: no door/keybox codes, no money amounts or promises, no times the case does not hold; money / move / hotel / low confidence → handover. Guest words are claims, not facts | `api/app/agent/guest.py`; eval: 0 code leaks in 27 cases ([evals/results.md](evals/results.md)) | done (A7) |
| Guest link | `/g/{token}`: token = reservation id + expiry, HMAC-SHA256 with a key derived from `SESSION_SECRET`; forged or expired → `404` and a friendly page. Minting (`POST /guest-links/{rsv}`) is staff-only; expiry = departure + 2 days. Reads 60/min and reports 5/10 min per reservation. The guest status view returns only state, next update time and guest line (no steps, owners, phones, notes or codes), and only for cases scoped to that reservation | `api/app/auth/guest_link.py`, `api/app/routers/guest.py` | done |
| Guest photos | Multipart, max 5 MB, JPEG/PNG/WebP by magic bytes (must match the declared type); EXIF/XMP/text chunks stripped without decoding the image; random id; kept in memory (prod: private bucket). Served only to staff with the stored type, `Content-Disposition: inline`, `nosniff`, `no-store` | `api/app/agent/photos.py` | done (in-memory store) |
| Ops assistant | `/ops/assistant` needs the session cookie (401), `/ops/assistant/live` a live ticket (1008). Writes need an explicit confirmation turn; only tool-returned ids; actor = staff user via ops assistant; codes masked in replies and tool results | `api/app/agent/ops.py`, `api/app/routers/ops.py` | done |
| Webhooks | Vonage signed JWT (HS256, `VONAGE_SIGNATURE_SECRET`) plus `payload_hash` check on `/webhooks/vonage/*`; unsigned requests pass only in mock mode, and mock mode never downloads a caller-supplied media URL; WhatsApp text and phone numbers are not logged | `api/app/routers/webhooks.py`, `api/app/integrations/vonage.py` | done (A4) |
| Approvals | KB revisions and cards go live only with a named approver; every change is an event | `kb_revisions`, `cards`, `case_events` | contracts done |
| Field sends | Real WhatsApp sends go only to names in `DISPATCH_PHONES` (strict allow-list); data-pack numbers are never called | `api/app/engine/actions.py` | done |
| Aikido | Scan on 28 Nov: 2 high, 1 medium, 2 low before; 1 high open after (blocked by the 14-day release rule) | [aikido-report.md](aikido-report.md) | scan done; PR app setup below |

## Aikido setup (one time, repo admin)
Aikido's docs recommend PR gating through the **Aikido PR Checks GitHub App** managed from the Aikido dashboard (no CI minutes, no workflow code). Source: https://help.aikido.dev/pr-and-release-gating/github-ci-pr-gating-via-aikido-dashboard

1. In Aikido, open Integrations → CI gating → GitHub.
2. Install the **Aikido PR Checks** app on the GitHub account and give it access to `ticketanic`.
3. In Aikido's GitHub CI page select the repo → **Setup PR Scans** → choose scans and the failure threshold (e.g. High).
4. In GitHub branch protection for `main`, mark the Aikido check as required (Aikido fails the check; GitHub decides whether that blocks the merge).
5. Optional release gate on `main`: create a token on Aikido's Continuous Integration settings page and save it as the repo secret `AIKIDO_CLIENT_API_KEY`. The `aikido-release-gate` job in `security.yml` then runs `aikido-api-client scan-release` exactly as documented at https://help.aikido.dev/pr-and-release-gating/cli-for-pr-and-release-gating/github-action-setup-for-aikido-cli-release-gating. Without the secret the job skips with a message.

The older `AikidoSec/github-actions-workflow` action is marked "not recommended" by Aikido in favour of the dashboard app, so it is not used.

Scan results and fixes: [docs/aikido-report.md](aikido-report.md).
