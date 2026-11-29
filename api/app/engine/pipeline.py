"""What runs after every new event or clock move: rules (E5) -> case engine (E7) -> timers (E8)."""

from datetime import datetime

from app.engine.actions import escalate_due, notify_case
from app.engine.cases import apply_hits, cases_at
from app.engine.email_facts import ingest_emails
from app.engine.learning import draft_kb_fixes, kb_store_for
from app.engine.replan import replan
from app.engine.store import Store
from app.rules.runner import run_rules


def run_pipeline(store: Store, t: datetime) -> list[str]:
    """Return the ids of cases that changed at time t."""
    ingest_emails(store, t, store.memo.setdefault("emails", set()))
    hits = run_rules(store, t)
    changed = apply_hits(store, t, hits)
    announce_opened(store, t, changed)
    draft_kb_fixes(store, hits, kb_store_for(store))
    changed += replan(store, t)
    changed += escalate_due(store, t, cases_at(store, t))
    return sorted(set(changed))


def announce_opened(store: Store, t: datetime, changed: list[str]) -> None:
    """Notify once per case when an urgent or high case is open (memo survives replays)."""
    seen: set[str] = store.memo.setdefault("announced", set())
    for case in cases_at(store, t):
        urgent = case.status == "open" and case.priority in ("urgent", "high")
        if urgent and case.case_id in changed and case.case_id not in seen:
            seen.add(case.case_id)
            notify_case(case, "opened")


def timers(store: Store, after: datetime, until: datetime) -> list[datetime]:
    """Times in (after, until] at which an open case must escalate."""
    return sorted(
        {
            c.escalate_at
            for c in cases_at(store, until)
            if c.status == "open" and c.escalate_at and after < c.escalate_at <= until
        }
    )
