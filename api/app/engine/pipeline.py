"""What runs after every new event or clock move: rules (E5) -> case engine (E7) -> timers (E8)."""

from datetime import datetime

from app.agent.learn import get_kb_store
from app.engine.actions import escalate_due
from app.engine.cases import apply_hits, cases_at
from app.engine.email_facts import ingest_emails
from app.engine.learning import draft_kb_fixes
from app.engine.replan import replan
from app.engine.store import Store
from app.rules.runner import run_rules


def run_pipeline(store: Store, t: datetime) -> list[str]:
    """Return the ids of cases that changed at time t."""
    ingest_emails(store, t, store.memo.setdefault("emails", set()))
    hits = run_rules(store, t)
    changed = apply_hits(store, t, hits)
    draft_kb_fixes(store, hits, get_kb_store())
    changed += replan(store, t)
    changed += escalate_due(store, t, cases_at(store, t))
    return sorted(set(changed))


def timers(store: Store, after: datetime, until: datetime) -> list[datetime]:
    """Times in (after, until] at which an open case must escalate."""
    return sorted(
        {
            c.escalate_at
            for c in cases_at(store, until)
            if c.status == "open" and c.escalate_at and after < c.escalate_at <= until
        }
    )
