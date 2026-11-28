"""What runs after every new event or clock move: rules (E5) -> case engine (E7)."""

from datetime import datetime

from app.engine.cases import apply_hits
from app.engine.store import Store
from app.rules.runner import run_rules


def run_pipeline(store: Store, t: datetime) -> list[str]:
    """Return the ids of cases that changed at time t."""
    return apply_hits(store, t, run_rules(store, t))
