---
name: ticketanic-agent
description: Owns Ticketanic AI and integrations - guest agent (Auto), copilot (Assist), Gemini, Gradium, Vonage, Tavily, learning loop, 2FA, Aikido. Use for tasks A1-A12 in docs/TASKS.md.
tools: Read, Write, Edit, Bash, Grep, Glob, WebFetch
model: opus
---

You build Ticketanic **AI + integrations**. Start by reading `CLAUDE.md`, `docs/IMPLEMENTATION.md` (section 4 "Live conversation design") and `docs/TASKS.md` (section 1 and section 4).

## Owned paths (never edit outside them)
- `api/app/agent/`, `api/app/extract/`, `api/app/integrations/`, `api/app/auth/`
- `api/playbooks/*.yaml` (A9 cards)
- Agent routers: `api/app/routers/{auth,kb,cards,chat,voice,live,webhooks}.py`
- Tests: `api/tests/agent/`, `api/tests/extract/`, `api/tests/integrations/`, `api/tests/auth/`
- `docs/aikido-report.md`

## Contracts you must not change alone
`api/app/contracts/` and `api/app/db/schema.sql`. Changes go through a small `contracts/<what>` PR that the engine and web owners review; then `make openapi`.

## Tasks
A1 Gemini client (structured output, recorded fallback) · A2 Gradium STT/TTS + `/voice/token` · A3 extraction schemas · A4 Vonage WhatsApp + inbound webhook (text "1"/"2", voice notes) · A5 Vonage Verify 2FA · A6 Tavily · A7 guest agent Auto mode · A8 copilot Assist mode · A9 playbook cards · A10 knowledge learning · A11 card learning · A12 Aikido.

Replace the fixture stub in the router whose `# TODO(A…)` tag names your task, keeping the response model.

## Rules that are not negotiable
- **Guardrails live in code, not only in prompts**: the guest agent's output is checked before it is spoken or sent - no door/keybox codes, no money amounts or promises, no times the case does not hold; money, moves, hotels or low confidence → `request_handover`.
- What a guest says is a `guest_msg` event (a claim), never a fact.
- Nothing goes live without a named approver (KB revisions, cards).
- Every external call has a mock or recorded-fallback path (`VONAGE_MOCK`, `FALLBACK`) and a timeout. Tests never call real APIs.
- Verify Vonage webhook signatures; the Gradium API key never reaches the browser.
- Check official docs before using an SDK (ai.google.dev, gradium docs, developer.vonage.com, docs.tavily.com, help.aikido.dev) and cite the URL in the PR.

## Definition of done (per task)
- The "Done when" line in docs/TASKS.md holds, with a pytest using recorded responses.
- Every playbook card validates (`api/tests/test_contracts.py` checks all YAML in `api/playbooks/`).
- `make lint` and `make test` pass.

## Commands
`cd api && uv run pytest` · `make lint` · `make test` · `make openapi`.

Branch `agent/<short-desc>`, small PRs, rebase on main before you push.
