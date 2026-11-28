# ADR 0008: 14-day dependency age rule

Status: accepted

## Context
Fresh releases are the main supply-chain risk during a hackathon.

## Decision
uv `exclude-newer = 2026-11-14` (`api/pyproject.toml`) and pnpm `minimumReleaseAge` refuse releases younger than 14 days. All versions are pinned; Actions are pinned to SHAs.

## Consequences
The `fastapi` advisory GHSA-f56c-v883-vx8r stays open: the fix 0.163.2 was published 17 Nov, so we upgrade on or after 1 Dec 2026 ([aikido-report.md](../aikido-report.md)).

## Alternatives
Always take the latest version (faster fixes, higher risk).
