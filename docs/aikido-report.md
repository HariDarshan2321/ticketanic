# Aikido report

Scan: 28 Nov 2026, repo `HariDarshan2321/ticketanic`. Before: 2 high, 1 medium, 2 low. After: 1 high open (blocked by our 14-day release rule), all others fixed.

| Finding | Severity | File | Root cause | Fix | Commit |
|---|---|---|---|---|---|
| `fastapi` DoS ([GHSA-f56c-v883-vx8r](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r)) | High | `api/pyproject.toml` | `fastapi==0.162.7` does quadratic work on many query, header or form parameters. | **Mitigated (middleware), upgrade on 1 Dec.** `api/app/limits.py` rejects more than 50 query parameters (413), more than 100 headers (431) and form bodies over 256 KB (413) before FastAPI parses them. Fixed in 0.163.2 (published 17 Nov 2026); our `exclude-newer` cutoff is 14 Nov 2026. | — |
| 3rd-party GitHub Actions not pinned | High | `.github/workflows/ci.yml`, `security.yml` | `uses:` pointed to moving tags (`@v4`). | Pin every action to a full commit SHA with a `# vX.Y.Z` comment. | `81ab28f` |
| JWT signature not verified | Medium | `api/app/integrations/vonage.py` | Claims were read from a second decode with `verify_signature: False`. A signed token with no `payload_hash` passed with any body. | One verified decode, `algorithms=["HS256"]`, `payload_hash` required. Tests: wrong secret, `alg=none`, HS512, tampered body, no `payload_hash`. | `9b4906b` |
| `actions/checkout` keeps git credentials | Low | `.github/workflows/ci.yml`, `security.yml` | Default `persist-credentials: true` leaves the token in `.git/config`. | `persist-credentials: false` on every checkout. | `ea97e86` |
| Dangerous use of `assert` | Low | `api/app/routers/live.py`, `api/app/integrations/gradium.py`, `api/app/agent/copilot.py` | `assert` is removed under `python -O`, so the checks disappear. | Explicit checks (`RuntimeError` or early return). Ruff rule S101 is now on for app code. | `2fa0dd4` |

## Open item: fastapi

- Our app runs Starlette 1.10.0. Starlette 1.3.1 and later limit forms to 1,000 fields, so the form case is reduced. Query and header cases are bounded by `api/app/limits.py`.
- Upgrade to `fastapi==0.163.2` on or after 1 Dec 2026, when it is 14 days old: change the pin and the `exclude-newer` date, then `uv lock`.

## Not in repo

Aikido also showed domain findings (missing CSP, HSTS, clickjacking header). These were for the placeholder domain `hello.com`, not our service. No change in this repo.
