"""Fixture data copied from the Arbio data pack (codes masked). Served while USE_FIXTURES=true."""

import json
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from app.contracts import (
    CardRecord,
    Case,
    CaseSummary,
    ChatResponse,
    KBFix,
    LiveTip,
    ReplayState,
)

FIXTURE_DIR = Path(__file__).parent


def _load(name: str) -> Any:
    return json.loads((FIXTURE_DIR / f"{name}.json").read_text())


@cache
def cases() -> list[Case]:
    return TypeAdapter(list[Case]).validate_python(_load("cases"))


def case(case_id: str) -> Case | None:
    return next((c for c in cases() if c.case_id == case_id), None)


def summaries() -> list[CaseSummary]:
    fields = CaseSummary.model_fields.keys()
    return [CaseSummary(**c.model_dump(include=set(fields))) for c in cases()]


@cache
def sources() -> dict[str, dict[str, dict[str, Any]]]:
    return _load("sources")


@cache
def kb_fixes() -> list[KBFix]:
    return TypeAdapter(list[KBFix]).validate_python(_load("kb_fixes"))


@cache
def cards() -> list[CardRecord]:
    return TypeAdapter(list[CardRecord]).validate_python(_load("cards"))


@cache
def replay() -> ReplayState:
    return ReplayState.model_validate(_load("replay"))


@cache
def chat() -> ChatResponse:
    return ChatResponse.model_validate(_load("chat"))


@cache
def live_tips() -> list[LiveTip]:
    return TypeAdapter(list[LiveTip]).validate_python(_load("live_tips"))
