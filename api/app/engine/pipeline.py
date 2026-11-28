"""What runs after every new event or clock move: rules (E5) -> case engine (E7)."""

from datetime import datetime

from app.engine.store import Store


def run_pipeline(store: Store, t: datetime) -> list[str]:
    """Return the ids of cases that changed at time t."""
    return []
