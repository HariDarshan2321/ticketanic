# ADR 0002: ClickHouse as an append-only event log

Status: accepted

## Context
We must show any moment (replay, audit) and join facts from many sources at time T.

## Decision
Six `MergeTree` tables, insert only (`api/app/db/schema.sql`). State at T is `argMax(value, (ts, seq))` with `ts <= T`. A case is the fold of its `case_events`. Rules are SQL files (`api/app/rules/`).

## Consequences
Rewind is a query, no deletes. Full audit trail. `seq` is per process, so the API runs one worker. Engine tests need a real ClickHouse (they skip without one).

## Alternatives
Postgres with updated rows (loses history). In-memory only (no replay, no audit).
