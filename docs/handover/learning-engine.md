# Learning engine: hand-over (Sat 28 Nov, exploration done, no code yet)

Branch `agent/learning-engine`, based on origin/main (0cefe99). This hand-over file is the only change; no code yet.

## Repo facts
- main has PR #1 and PR #5: default `gemini-4-neon`, stream model `gemini-4-hydrogen`, fallback `gemini-3.8-flash` (GeminiSettings in app/extract/gemini.py). PR #3 (Carbon default) is still open. New per-job settings supersede it: `GEMINI_MODEL_LEARNING` / `_AGENT` / `_EXTRACTION` default `gemini-4-carbon`, plus `GEMINI_EMBED_MODEL`.
- The engine stack (loader, Store, R1-R4, `Hit{rule,scope,scope_ids,evidence,data}` in app/rules/runner.py) is not on main. It's on origin/engine/r4-bot-claims; PR #2 (engine/s02-radar) is open. Don't import app.rules: take Hit-shaped input via a Protocol, plus a data-pack adapter (JSON + A3 extractors with recorded fallbacks).
- Nothing calls `draft_kb_fix`. routers/kb.py only does one-step approval. The guest agent's FixtureContextProvider (app/agent/context.py) reads KB straight from fixtures `knowledge.json`, so approvals never reach the guest. It needs a small overlay of live revisions (agent-area file: keep the change small and list it in the PR).
- The recorded fallback `extract/fallbacks/kb_fix/kne-4ce8284acf81.json` invents claims ("Passwort on sticker", "3 minutes, Power/Fiber lights"). Use it as a grounding-check test case.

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

## Three workarounds needed before building
1. **Engine rules are not on main.** R2-R4 and the engine `Hit` model live on `origin/engine/r4-bot-claims` (PR #2 is open for the first slice). The learning engine takes rule hits through a Protocol with the same shape (`rule, scope, scope_ids, evidence, data`) and also reads the data pack directly (JSON plus the A3 extractors `job_note_facts` / `email_facts`, which have recorded fallbacks). That way it works without ClickHouse and plugs into the engine once that lands.
2. **The guest agent never sees approved knowledge.** `FixtureContextProvider.load` in `api/app/agent/context.py` reads KB bodies straight from `fixtures.sources()["knowledge.json"]`. It needs a small overlay so that the newest live (manager-approved) revision of each entry wins and archived entries drop out. This is in HariDarshan's agent area: keep the change small and list it in the PR.
3. **Saved Gemini drafts can contain unsupported claims.** `api/app/extract/fallbacks/kb_fix/kne-4ce8284acf81.json` adds "Passwort: on the sticker under the router" and "about 3 minutes until the Power/Fiber lights are steady". Neither is in job 31906841. Use it as the fixture for the grounding check: both claims must be dropped or flagged before the suggestion reaches the operations agent.

## Requirements recap (from Hüseyin)
- Suggestions are add / update / remove, each with cited evidence (source file + id) and a confidence score. Nothing goes live automatically.
- Two-step approval: `proposed → agent_approved | agent_rejected`, then `agent_approved → manager_approved (live) | manager_rejected`. An agent edit creates a new draft version. Every step records who, when and why. The agent queue sits behind an adapter (our UI now, the ticket system later).
- The system learns from staff, not from guests. Guest statements are never evidence on their own.
- Gemini: `gemini-4-carbon` for the learning work (drafting + grounding check), a separate embeddings model for dedup and question clustering. Per-job env settings, all Carbon by default except embeddings.
- Contracts and `schema.sql` changes go in their own `contracts/…` PR first, with `make openapi`. Tests never hit real APIs.
- Done means: S09 update suggestion with evidence → agent approves → manager approves → the guest agent answers Henrik correctly; one add and one remove end to end; tests; PRs; a plain explanation of methods and models for Hüseyin.
