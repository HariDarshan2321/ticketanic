"""Run collision rules over facts/events as of time t (E5). Each rule is one SQL file here."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import Field

from app.contracts import Evidence
from app.contracts.cases import Scope
from app.contracts.common import BERLIN, Contract
from app.engine.store import Store
from app.engine.topics import topic_of_messages
from app.rules.thanks import is_thanks

RULES_DIR = Path(__file__).parent
log = logging.getLogger(__name__)

R1_PROVIDER = "vendor_b"  # the lock that loses its keypad link when the battery is low
R1_BATTERY_BELOW = 20
R2_ATTRIBUTES = ("backup_code", "wifi_ssid", "door_code")
R8_FAULT = r"heating|boiler|hot water|radiator|heizung|therme|\bf\.[0-9]+"
R8_LOOKBACK_DAYS = 30
R3_SERVICES = ("heating", "hot_water", "water", "electricity", "lift", "internet")


class Hit(Contract):
    rule: str
    scope: Scope
    scope_ids: list[str] = Field(min_length=1)
    evidence: list[Evidence]
    data: dict[str, str] = Field(default_factory=dict)


@dataclass(frozen=True)
class Rule:
    id: str
    sql_file: str
    params: Callable[[datetime], dict[str, Any]]
    keep: Callable[["Hit"], bool] = lambda _hit: True
    tag: Callable[["Hit"], dict[str, str]] = lambda _hit: {}

    @property
    def sql(self) -> str:
        return (RULES_DIR / self.sql_file).read_text()


RULES: tuple[Rule, ...] = (
    Rule(
        "R1",
        "r1_battery_vs_arrival.sql",
        lambda t: {
            "t": t,
            "tz": str(BERLIN),
            "provider": R1_PROVIDER,
            "battery_below": R1_BATTERY_BELOW,
        },
    ),
    Rule("R2", "r2_source_conflict.sql", lambda t: {"t": t, "attributes": list(R2_ATTRIBUTES)}),
    Rule(
        "R3",
        "r3_email_changes_fact.sql",
        lambda t: {"t": t, "services": list(R3_SERVICES), "tz": str(BERLIN)},
    ),
    Rule("R4", "r4_bot_claim_vs_data.sql", lambda t: {"t": t, "tz": str(BERLIN)}),
    Rule("R5", "r5_double_booking.sql", lambda t: {"t": t, "tz": str(BERLIN)}),
    Rule(
        "R8",
        "r8_repeat_fault.sql",
        lambda t: {"t": t, "tz": str(BERLIN), "fault": R8_FAULT, "days": R8_LOOKBACK_DAYS},
    ),
    Rule(
        "E9",
        "e9_unread_chats.sql",
        lambda t: {"t": t},
        keep=lambda hit: not is_thanks(hit.data["message_id"], hit.data["text"]),
        tag=lambda hit: {"topic": topic_of_messages(hit.data["recent"].split("\x1f")[:3])},
    ),
)


def run_rule(store: Store, rule: Rule, t: datetime) -> list[Hit]:
    hits = []
    for row in store.query(rule.sql, rule.params(t)):
        evidence = [
            Evidence(label=label, source_file=file, source_id=src)
            for label, file, src in row["evidence"]
        ]
        hit = Hit(
            rule=rule.id,
            scope=row["scope"],
            scope_ids=list(row["scope_ids"]),
            evidence=evidence,
            data=dict(row["data"]),
        )
        if rule.keep(hit):
            hit.data.update(rule.tag(hit))
            hits.append(hit)
    return hits


def run_rules(store: Store, t: datetime, only: tuple[str, ...] | None = None) -> list[Hit]:
    """All hits at time t, in rule order (R1 before R2, so merges see the bigger case first)."""
    return [
        h for rule in RULES if only is None or rule.id in only for h in run_rule(store, rule, t)
    ]
