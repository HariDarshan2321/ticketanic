# ADR 0005: One live stream with Auto and Assist modes

Status: accepted

## Context
The agent should solve simple cases alone, and a human must take over money, moves and hotels without losing context.

## Decision
One WebSocket `/live/{reservation_id}` (`api/app/routers/live.py`). Auto: agent speaks. Assist: tips for the human. Guardrails or a guest request for money, a move or a hotel switch Auto to Assist and send a handover summary.

## Consequences
The human sees the full transcript and case at once. Chat (`/chat`) reuses the same agent without audio.

## Alternatives
Two separate systems for bot and human (context lost at handover).
