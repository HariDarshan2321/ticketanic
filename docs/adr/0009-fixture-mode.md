# ADR 0009: Fixture mode for deterministic demos

Status: accepted

## Context
Stage demos fail on network, quota or half-built features.

## Decision
`USE_FIXTURES=true` serves typed data copied from the pack (`api/app/fixtures/`); routes not yet real return 501 when it is off. Each partner has a mock without a key, and Gemini replays recorded responses (`api/app/extract/fallbacks/`, `GEMINI_FALLBACK=1`).

## Consequences
Tests never call real APIs (`pytest -m live` opts in). The live API currently runs in fixture mode, so the radar shows fixture cases, not ClickHouse output.

## Alternatives
Live only (fragile on stage).
