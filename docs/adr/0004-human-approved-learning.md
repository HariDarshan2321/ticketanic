# ADR 0004: Learning needs a named human, never a guest

Status: accepted

## Context
Interview: "not learn from guests"; trust Guest Communication to say knowledge is wrong.

## Decision
KB fixes and card drafts are stored as pending rows. They go live only through `/kb/{id}/approve` or `/cards/{id}/approve` with an approver name (`api/app/agent/learn.py`). Evidence from guest sources raises `GuestClaimError`. Guest words are stored as `guest_msg` events with `claim: true`.

## Consequences
Slower learning, but every change has who, when and why. The agent reloads context each turn, so an approved fix is used on the next answer.

## Alternatives
Auto-apply drafts above a confidence score.
