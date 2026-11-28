"""Read-only smoke check of a deployed API: `make smoke` (API_BASE overrides the target)."""

import os
import sys
from dataclasses import dataclass

import httpx

DEFAULT_BASE = "https://ticketanic-api-tjuf7he3ma-ew.a.run.app"
TIMEOUT_S = 20.0


@dataclass(frozen=True)
class Check:
    method: str
    path: str
    expect: int
    body: dict | None = None


CHECKS = (
    Check("GET", "/health", 200),
    Check("GET", "/docs", 200),
    Check("GET", "/openapi.json", 200),
    Check("GET", "/radar", 401),
    Check("GET", "/replay", 401),
    Check("GET", "/kb", 401),
    Check("GET", "/cards", 401),
    Check("GET", "/auth/me", 401),
    Check("GET", "/voice/token", 401),
    Check("POST", "/kb/x/approve", 401, {"action": "approve", "approver": "smoke"}),
    Check("POST", "/webhooks/vonage/inbound", 401, {"message_type": "text", "text": "smoke"}),
)


def run(base: str) -> bool:
    ok_all = True
    rows = []
    with httpx.Client(base_url=base, timeout=TIMEOUT_S) as client:
        for check in CHECKS:
            try:
                got = str(client.request(check.method, check.path, json=check.body).status_code)
            except httpx.HTTPError as err:
                got = type(err).__name__
            ok = got == str(check.expect)
            ok_all &= ok
            rows.append((("PASS" if ok else "FAIL"), check.method, check.path, check.expect, got))
    sys.stdout.write(f"smoke {base}\n")
    for result, method, path, expect, got in rows:
        sys.stdout.write(f"  {result}  {method:<4} {path:<28} want {expect}  got {got}\n")
    return ok_all


if __name__ == "__main__":
    sys.exit(0 if run(os.environ.get("API_BASE", DEFAULT_BASE).rstrip("/")) else 1)
