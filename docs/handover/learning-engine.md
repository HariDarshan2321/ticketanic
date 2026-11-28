# Learning engine: hand-over (Sat 28 Nov, exploration done, no code yet)

Worktree `/Users/huseyinsezgin/Downloads/Hackathon/ticketanic-learn`, branch `agent/learning-engine` = origin/main (0cefe99). Nothing committed or pushed.

## Repo facts
- main has PR #1 and PR #5: default `gemini-4-neon`, stream model `gemini-4-hydrogen`, fallback `gemini-3.8-flash` (GeminiSettings in app/extract/gemini.py). PR #3 (Carbon default) is still open. New per-job settings supersede it: `GEMINI_MODEL_LEARNING` / `_AGENT` / `_EXTRACTION` default `gemini-4-carbon`, plus `GEMINI_EMBED_MODEL`.
- The engine stack (loader, Store, R1-R4, `Hit{rule,scope,scope_ids,evidence,data}` in app/rules/runner.py) is not on main. It's on origin/engine/r4-bot-claims; PR #2 (engine/s02-radar) is open. Don't import app.rules: take Hit-shaped input via a Protocol, plus a data-pack adapter (JSON + A3 extractors with recorded fallbacks).
- Nothing calls `draft_kb_fix`. routers/kb.py only does one-step approval. The guest agent's FixtureContextProvider (app/agent/context.py) reads KB straight from fixtures `knowledge.json`, so approvals never reach the guest. It needs a small overlay of live revisions (agent-area file: keep the change small and list it in the PR).
- The recorded fallback `extract/fallbacks/kb_fix/kne-4ce8284acf81.json` invents claims ("Passwort on sticker", "3 minutes, Power/Fiber lights"). Use it as a grounding-check test case.
- gh on this Mac: `PATH=/Library/Developer/CommandLineTools/usr/bin:$PATH gh ...` (gh is x86_64, /usr/bin/git shim fails under Rosetta).

## Data-pack examples (generic code, no S-ids outside tests)
- UPDATE: job 31906841 (15.11: Vodafone Station → FRITZ!Box 5590 Fiber, SSID KB12-5G) vs kne-4ce8284acf81 on unt-467bd4d4d64f. Henrik is rsv-c3c3c18f9dec, conversation b7edc63a.
- UPDATE (R3): email 809c7b4d (door code from 01.12.2026) vs kne-703be3faee5d "Code November 2026". Mask codes.
- ADD: staff answer in conv d26e9ade (Kanalblick Loft, laundromat "Waschsalon Kanal" 300 m, until 22:00) + job 31730940 (machine out of order). Loft 31: one electric heater, hallway cupboard (job 31370298 + staff msg in fe0122b6). This grounds Anna (no second heater).
- ADD + REMOVE: heating email 9acba215 (front building, no heating/hot water Sat 28.11 08:00-~16:00) → time-bound notice; after 16:00 → archive suggestion (expired).
- Near-duplicates: embedding cosine; synthetic fixture.
- Gap marker: auto-reply "I have passed this on to my colleagues" / "weitergegeben".

## Plan
1. contracts/kb-suggestions PR (KBSuggestion, statuses proposed → agent_approved/agent_rejected → manager_approved/manager_rejected, versions, reviews, evidence, confidence, grounding flags; schema.sql table; fixtures; make openapi).
2. api/app/learning/: sources, drafting (Carbon structured output), grounding pass, embeddings, workflow state machine, review adapter Protocol, store.
3. Endpoints: GET /kb/suggestions?status=, POST /kb/suggestions/{id}/agent-review, /manager-review, POST /kb/suggestions/run.
4. Tests with mocks only; E2E S09 update + one add + one remove.
5. PRs + ticketanic-reviewer; no merge or force-push without Hüseyin.
