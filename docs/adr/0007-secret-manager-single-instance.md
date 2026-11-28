# ADR 0007: Secret Manager and one always-on Cloud Run instance

Status: accepted

## Context
Keys must not live in the image or the deploy script. Several stores (chat agents, KB and card stores, Vonage task map, replay clock) are in memory.

## Decision
`scripts/deploy-api.sh` puts each secret in Secret Manager and binds it to the runtime account. Cloud Run runs `--min-instances 1 --max-instances 1 --no-cpu-throttling --timeout 3600`.

## Consequences
No cold start, WebSockets stay up, in-memory state is consistent. Trade-off: no horizontal scale, and a restart loses in-memory state. Moving those stores to ClickHouse removes the limit (Planned).

## Alternatives
Autoscaling with in-memory state (users would hit different state).
