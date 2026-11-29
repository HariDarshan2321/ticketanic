"""What the guest agent and copilot may know about one stay, behind a swappable provider."""

import asyncio
import itertools
import re
from collections.abc import Callable
from datetime import datetime
from functools import cache
from typing import TYPE_CHECKING, Any, Protocol

from pydantic import BaseModel, Field

from app import fixtures
from app.agent.kb_store import KBStore, latest_approved
from app.agent.property_memory import PropertyMemory, build_memory
from app.contracts import Case, CaseEvent, CaseEventType, Event
from app.contracts.common import BERLIN
from app.settings import get_settings

if TYPE_CHECKING:
    from app.engine.clock import ReplayClock
    from app.engine.fixture_state import FixtureState

MASK = "••••"


class KBEntry(BaseModel):
    entry_id: str
    title: str
    body: str
    scope_id: str = Field(description="unit/building/property/city id the entry is linked to.")


class AgentContext(BaseModel):
    reservation_id: str
    guest_name: str | None = None
    language: str = "en"
    unit_id: str | None = None
    building_id: str | None = None
    cases: list[Case] = Field(default_factory=list)
    kb: list[KBEntry] = Field(default_factory=list)
    unit_facts: dict[str, str] = Field(default_factory=dict)
    address: str | None = None
    city: str | None = None
    memory: PropertyMemory | None = None
    secrets: list[str] = Field(
        default_factory=list, description="Door/keybox code values; never sent or spoken."
    )

    def case(self, case_id: str) -> Case | None:
        return next((c for c in self.cases if c.case_id == case_id), None)

    @property
    def main_case(self) -> Case | None:
        open_cases = [c for c in self.cases if c.status == "open"]
        reservation_first = sorted(open_cases, key=lambda c: c.scope != "reservation")
        return reservation_first[0] if reservation_first else None

    def case_texts(self) -> list[str]:
        out: list[str] = []
        for c in self.cases:
            out += [c.title, c.next_step or "", c.guest_line or "", *(s.text for s in c.steps)]
        return out


class ContextProvider(Protocol):
    """Fixture-backed in fixture mode, engine-backed (ClickHouse) otherwise."""

    async def load(self, reservation_id: str) -> AgentContext: ...

    async def add_case_event(
        self, case_id: str, type: CaseEventType, data: dict[str, Any], actor: str
    ) -> CaseEvent: ...

    async def log_event(self, event: Event) -> None: ...

    async def case_history(self, case_id: str) -> list[CaseEvent]: ...

    def next_seq(self) -> int: ...


_CODE_NEAR = re.compile(
    r"(?i)(code|keybox|key box|pin|schlüssel|türcode|code d'accès|código)\D{0,20}(\d{3,8})"
)


def extract_secrets(texts: list[str]) -> list[str]:
    return sorted({m.group(2) for t in texts for m in _CODE_NEAR.finditer(t)})


def mask_secrets(text: str, secrets: list[str]) -> str:
    for s in secrets:
        text = text.replace(s, MASK)
    return _CODE_NEAR.sub(lambda m: m.group(0).replace(m.group(2), MASK), text)


class FixtureContextProvider:
    """Reads app/fixtures; writes go to in-memory lists so tests can inspect them."""

    def __init__(
        self,
        kb_store: KBStore | None = None,
        sources: dict[str, dict[str, dict[str, Any]]] | None = None,
        cases: list[Case] | None = None,
        state: "FixtureState | None" = None,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        self.now = now
        self._state = state
        self._kb_store = kb_store
        self._sources = sources
        self._cases = cases
        self.events: list[Event] = []
        self.case_events: list[CaseEvent] = []
        self._seq = itertools.count(100_000)

    def next_seq(self) -> int:
        return next(self._seq)

    async def load(self, reservation_id: str) -> AgentContext:
        src = self._sources if self._sources is not None else fixtures.sources()
        all_cases = self._all_cases()
        rsv = src.get("reservations.json", {}).get(reservation_id, {})
        guest = rsv.get("guest", {})
        unit_id = rsv.get("unitResourceId")
        unit = src.get("units.json", {}).get(unit_id or "", {})
        cases = [c for c in all_cases if _touches(c, reservation_id, unit_id)]
        ancestors = _ancestors(src, unit)
        building_id = next(
            (a["resourceId"] for a in ancestors if a.get("layer") == "building"),
            next((c.building_id for c in cases if c.building_id), None),
        )
        scope = {i for i in (unit_id, building_id, *(a["resourceId"] for a in ancestors)) if i}
        kb = [
            KBEntry(
                entry_id=entry_id,
                title=rec["latestRevision"]["title"],
                body=rec["latestRevision"]["bodyMarkdown"],
                scope_id=linked[0],
            )
            for entry_id, rec in src.get("knowledge.json", {}).items()
            if rec.get("status") == "published" and rec.get("aiEligible", True)
            if (
                linked := [
                    k["resourceId"] for k in rec.get("links", []) if k["resourceId"] in scope
                ]
            )
        ]
        kb = _with_approved_revisions(kb, self._store(), scope)
        facts = _unit_facts(unit, rsv)
        secrets = extract_secrets([*(k.body for k in kb), *facts.values()])
        address, city = _address(src.get("properties.json", {}), unit.get("parent"))
        memory = build_memory(
            self._job_sources(src),
            all_cases,
            unit_id,
            building_id,
            self.now() if self.now else datetime.now(BERLIN),
        )
        return AgentContext(
            reservation_id=reservation_id,
            guest_name=guest.get("firstName"),
            language=guest.get("preferredLanguage") or "en",
            unit_id=unit_id,
            building_id=building_id,
            cases=cases,
            kb=kb,
            unit_facts=facts,
            secrets=secrets,
            address=address,
            city=city,
            memory=memory,
        )

    def _job_sources(self, src: dict[str, dict[str, dict[str, Any]]]) -> dict[str, dict[str, Any]]:
        if self._sources is not None:
            return src
        from app.agent import ops_names

        recs = ops_names.records()
        return {**src, "cleaning_and_repairs.json": recs["cleaning_and_repairs.json"]}

    def _all_cases(self) -> list[Case]:
        if self._cases is not None:
            return self._cases
        return self._state.cases() if self._state is not None else fixtures.cases()

    def _store(self) -> KBStore:
        if self._kb_store is None:
            from app.agent.learn import get_kb_store  # learn imports the Gemini client

            self._kb_store = get_kb_store()
        return self._kb_store

    async def add_case_event(
        self, case_id: str, type: CaseEventType, data: dict[str, Any], actor: str
    ) -> CaseEvent:
        event = CaseEvent(
            case_id=case_id,
            ts=datetime.now(BERLIN),
            seq=self.next_seq(),
            type=type,
            data=data,
            actor=actor,
        )
        self.case_events.append(event)
        if self._state is not None:
            self._state.record(event)
        return event

    async def log_event(self, event: Event) -> None:
        self.events.append(event)

    async def case_history(self, case_id: str) -> list[CaseEvent]:
        return [e for e in self.case_events if e.case_id == case_id]


def _with_approved_revisions(kb: list[KBEntry], store: KBStore, scope: set[str]) -> list[KBEntry]:
    """Approved KB fixes (A10) replace the data-pack text from the next turn on."""
    out: list[KBEntry] = []
    for entry in kb:
        if rev := latest_approved(store, entry.entry_id):
            entry = entry.model_copy(update={"title": rev.title, "body": rev.body})
        out.append(entry)
    return out


def _ancestors(
    src: dict[str, dict[str, dict[str, Any]]], unit: dict[str, Any]
) -> list[dict[str, Any]]:
    """Building, property and city above a unit, through the `parent` pmsId chain."""
    by_pms = {r.get("pmsId"): r for r in src.get("properties.json", {}).values()}
    out: list[dict[str, Any]] = []
    parent = unit.get("parent")
    while (rec := by_pms.get(parent)) is not None and rec not in out:
        out.append(rec)
        parent = rec.get("parent")
    return out


def _touches(case: Case, reservation_id: str, unit_id: str | None) -> bool:
    ids = set(case.scope_ids)
    return case.status == "open" and (
        reservation_id in ids or (unit_id is not None and unit_id in ids)
    )


def _address(
    properties: dict[str, dict[str, Any]], parent: str | None
) -> tuple[str | None, str | None]:
    by_pms = {p.get("pmsId"): p for p in properties.values()}
    address = city = None
    while parent and (node := by_pms.get(parent)):
        addr = (node.get("profile") or {}).get("address") or {}
        address = address or addr.get("publicAddress") or addr.get("fullAddress")
        city = city or node.get("city") or addr.get("city")
        parent = node.get("parent")
    return address, city


def _unit_facts(unit: dict[str, Any], rsv: dict[str, Any]) -> dict[str, str]:
    facts: dict[str, str] = {}
    profile = unit.get("profile", {})
    if name := profile.get("name") or rsv.get("listingName"):
        facts["name"] = name
    for key, value in (profile.get("technical") or {}).items():
        if value:
            facts[f"technical:{key}"] = value
    if notes := (unit.get("operationalInfo") or {}).get("notes"):
        facts["notes"] = notes
    wifi = profile.get("wifiDetails") or {}
    for key in ("ssid", "password", "routerLocation", "instructions"):
        value = wifi.get(key)
        # The data pack masks unset passwords; a masked value is not guest-facing data.
        if value and MASK not in value:
            facts[f"wifi:{key}"] = value
    for key in ("arrivalDate", "departureDate", "checkInTime", "checkOutTime"):
        if rsv.get(key):
            facts[f"reservation:{key}"] = rsv[key]
    composition = (rsv.get("guest") or {}).get("composition") or {}
    if composition:
        facts["guests"] = ", ".join(f"{k}={v}" for k, v in composition.items() if v)
    return facts


class EngineContextProvider:
    """Real mode: cases and guest writes go through the replay clock's ClickHouse store."""

    def __init__(self, clock: "ReplayClock | None" = None, kb_store: KBStore | None = None) -> None:
        self._clock = clock
        self._kb_store = kb_store

    @property
    def clock(self) -> "ReplayClock":
        if self._clock is None:
            from app.engine.clock import get_clock

            self._clock = get_clock()
        return self._clock

    def next_seq(self) -> int:
        return self.clock.store.next_seq()

    async def load(self, reservation_id: str) -> AgentContext:
        cases = await asyncio.to_thread(self._cases)
        return await FixtureContextProvider(
            kb_store=self._kb_store, cases=cases, now=lambda: self.clock.t
        ).load(reservation_id)

    def _cases(self) -> list[Case]:
        from app.engine.cases import cases_at

        clock = self.clock
        clock.refresh()
        return cases_at(clock.store, clock.t)

    async def add_case_event(
        self, case_id: str, type: CaseEventType, data: dict[str, Any], actor: str
    ) -> CaseEvent:
        return await asyncio.to_thread(self._add_case_event, case_id, type, data, actor)

    def _add_case_event(
        self, case_id: str, type: CaseEventType, data: dict[str, Any], actor: str
    ) -> CaseEvent:
        clock = self.clock
        with clock.lock:
            event = CaseEvent(
                case_id=case_id,
                ts=clock.t,
                seq=clock.store.next_seq(),
                type=type,
                data=data,
                actor=actor,
            )
            clock.store.insert_case_events([event])
        return event

    async def log_event(self, event: Event) -> None:
        await asyncio.to_thread(self._log_event, event)

    def _log_event(self, event: Event) -> None:
        from app.contracts import InputRequest
        from app.engine.live_input import build
        from app.engine.store import MESSAGE_COLS

        clock = self.clock
        text = str(event.payload.get("text") or "")
        reservation_id = next((i for i in event.entity_ids if i.startswith("rsv-")), None)
        if reservation_id is None or not text:
            return
        channel = str(event.payload.get("channel") or "chat")
        with clock.lock:
            body = InputRequest(kind="guest_message", reservation_id=reservation_id, text=text)
            built, facts, messages = build(body, clock.store, clock.t, clock.hierarchy)
            payload = built.payload | {k: v for k, v in event.payload.items() if k != "text"}
            built = built.model_copy(
                update={"actor": event.actor, "payload": payload, "source_file": f"live:{channel}"}
            )
            sender = "guest" if event.kind == "guest_msg" else "agent"
            for row in messages:
                row[MESSAGE_COLS.index("sender")] = sender
                row[MESSAGE_COLS.index("channel")] = channel
            if event.kind != "guest_msg":
                clock.store.insert_events([built.model_copy(update={"kind": event.kind})])
                clock.store.insert_rows("messages", MESSAGE_COLS, messages)
                return
            clock.store.insert_facts(facts)
            clock.store.insert_rows("messages", MESSAGE_COLS, messages)
            clock.ingest(built)

    async def case_history(self, case_id: str) -> list[CaseEvent]:
        from app.engine.cases import history

        clock = self.clock
        found = await asyncio.to_thread(history, clock.store, clock.t, case_id)
        return found.get(case_id, [])


@cache
def get_context_provider() -> ContextProvider:
    """FastAPI dependency: engine-backed unless USE_FIXTURES is on."""
    if not get_settings().use_fixtures:
        return EngineContextProvider()
    from app.engine.fixture_state import get_fixture_state

    return FixtureContextProvider(state=get_fixture_state())
