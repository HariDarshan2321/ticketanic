# Security

| Area | Measure | Where | Status |
|---|---|---|---|
| Login | bcrypt password (`STAFF_PASSWORD_HASH`) + Vonage Verify v2 SMS code; HMAC-signed, http-only, SameSite=Lax session cookie (Secure on https) with expiry; `require_staff` dependency for staff routes; login and verify rate-limited to 10/min per IP; refuses to run live without a hash or with the default `SESSION_SECRET` | `api/app/auth/`, `api/app/routers/auth.py` | done (A5); mock code `123456` only while Vonage keys are missing |
| Secrets | Only in `.env` (gitignored); `.env.example` lists every key; `SecretStr` in settings; Gradium key stays server-side (browser gets short-lived tokens) | `.env.example`, `api/app/settings.py` | done |
| Secret scanning | gitleaks on every PR, push and nightly | `.github/workflows/security.yml` | done |
| Dependencies | Pinned versions; uv `exclude-newer` and pnpm `minimumReleaseAge` refuse releases younger than 14 days; `pip-audit` and `pnpm audit` in CI | `api/pyproject.toml`, `web/pnpm-workspace.yaml`, `security.yml` | done |
| Door codes | Masked in fixtures (test enforces); API masks codes by role (E11) | `api/tests/test_contracts.py` | fixtures done, API E11 |
| Guest agent | Guardrails in code before anything is sent: no door/keybox codes, no money amounts or promises, no times the case does not hold; money / move / hotel / low confidence → handover. Guest words are claims, not facts | `api/app/agent/guest.py` | planned A7 |
| Webhooks | Vonage signed JWT (HS256, `VONAGE_SIGNATURE_SECRET`) plus `payload_hash` check on `/webhooks/vonage/*`; unsigned requests pass only in mock mode, and mock mode never downloads a caller-supplied media URL; WhatsApp text and phone numbers are not logged | `api/app/routers/webhooks.py`, `api/app/integrations/vonage.py` | done (A4) |
| Approvals | KB revisions and cards go live only with a named approver; every change is an event | `kb_revisions`, `cards`, `case_events` | contracts done |
| Aikido | PR gating + release gate | see below | needs one-time setup |

## Aikido setup (one time, repo admin)
Aikido's docs recommend PR gating through the **Aikido PR Checks GitHub App** managed from the Aikido dashboard (no CI minutes, no workflow code). Source: https://help.aikido.dev/pr-and-release-gating/github-ci-pr-gating-via-aikido-dashboard

1. In Aikido, open Integrations → CI gating → GitHub.
2. Install the **Aikido PR Checks** app on the GitHub account and give it access to `ticketanic`.
3. In Aikido's GitHub CI page select the repo → **Setup PR Scans** → choose scans and the failure threshold (e.g. High).
4. In GitHub branch protection for `main`, mark the Aikido check as required (Aikido fails the check; GitHub decides whether that blocks the merge).
5. Optional release gate on `main`: create a token on Aikido's Continuous Integration settings page and save it as the repo secret `AIKIDO_CLIENT_API_KEY`. The `aikido-release-gate` job in `security.yml` then runs `aikido-api-client scan-release` exactly as documented at https://help.aikido.dev/pr-and-release-gating/cli-for-pr-and-release-gating/github-action-setup-for-aikido-cli-release-gating. Without the secret the job skips with a message.

The older `AikidoSec/github-actions-workflow` action is marked "not recommended" by Aikido in favour of the dashboard app, so it is not used.

Scan results and fixes go in `docs/aikido-report.md` (task A12).
