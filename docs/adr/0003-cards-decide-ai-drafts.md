# ADR 0003: Playbook cards decide; AI only reads and drafts

Status: accepted

## Context
The operator's know-how lives in people's heads. An LLM that picks owners or money is not auditable.

## Decision
A rule hit matches a YAML card by `trigger_rule` + `match` (`api/app/engine/cards.py`). The card sets scope, team, person rule, steps, escalation, guest line and close state. Gemini extracts facts, answers guests from the case, and drafts KB text and cards.

## Consequences
Every decision traces to a card file and version. Cards are validated by `Card` in tests (`api/tests/test_playbooks.py`). A hit with no card goes to team `unassigned`.

## Alternatives
Let the LLM choose the next step (not repeatable, not reviewable).
