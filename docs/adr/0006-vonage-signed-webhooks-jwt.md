# ADR 0006: Vonage signed webhooks and JWT auth

Status: accepted

## Context
The webhook URL is public; a forged "1" or voice note would close real work.

## Decision
Every webhook needs `Authorization: Bearer <JWT>` HS256 with `VONAGE_SIGNATURE_SECRET`, and `payload_hash` must equal the SHA-256 of the raw body (`check_signature` in `api/app/integrations/vonage.py`). Outbound calls and media download use the application JWT.

## Consequences
Unsigned requests pass only in mock mode, and mock mode never fetches a caller-supplied URL. Tests cover wrong secret, `alg=none`, HS512, tampered body and missing hash.

## Alternatives
IP allow-listing (Vonage does not publish stable ranges for this).
