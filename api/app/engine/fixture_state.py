"""Process-wide fixture state for USE_FIXTURES=true: case events and replay clock in memory."""

import threading
import time
from datetime import datetime, timedelta
from functools import cache
from typing import Any

from app import fixtures
from app.contracts import Case, CaseEvent, Evidence, ReplayCommand, ReplayState
from app.engine.cases import apply_event, fold

ESCALATE_TEAM = "property_management_lead"


class FixtureError(Exception):
    pass


class FixtureState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self._base = {c.case_id: c for c in fixtures.cases()}
            self._events: list[CaseEvent] = []
            self._seq = 1_000_000
            self._replay = fixtures.replay().model_copy(deep=True)
            self._wall: float | None = None

    # --- clock ----------------------------------------------------------------------------
    @property
    def t(self) -> datetime:
        return self.replay().t

    def replay(self) -> ReplayState:
        with self.lock:
            r = self._replay
            if r.playing and self._wall is not None:
                now = time.monotonic()
                self._move(r.t + timedelta(seconds=(now - self._wall) * r.speed))
                self._wall = now
            return r.model_copy(deep=True)

    def command(self, body: ReplayCommand) -> ReplayState:
        with self.lock:
            r = self._replay
            if body.t is not None and body.t <= r.start:
                self.reset()
                r = self._replay
            elif body.t is not None:
                self.replay()
                self._move(body.t)
            if body.fire is not None:
                event = next((e for e in r.events if e.event_id == body.fire), None)
                if event is None or not event.conditional:
                    raise FixtureError("fire needs a conditional event_id")
                event.fired = True
            if body.play is not None:
                self.replay()
                r.playing = body.play and r.t < r.end
                self._wall = time.monotonic() if r.playing else None
            return self.replay()

    def _move(self, t: datetime) -> None:
        r = self._replay
        if t >= r.end:
            t, r.playing, self._wall = r.end, False, None
        if t < r.t:
            self._events = [e for e in self._events if e.ts <= t]
        r.t = t
        for event in r.events:
            event.fired = event.fired or (not event.conditional and event.at <= t)

    # --- cases ----------------------------------------------------------------------------
    def cases(self, t: datetime | None = None) -> list[Case]:
        with self.lock:
            at = t or self.t
            events = [e for e in self._events if e.ts <= at]
            out = [self._view(base, events) for base in self._base.values()]
            new_ids = dict.fromkeys(e.case_id for e in events if e.case_id not in self._base)
            for case_id in new_ids:
                folded = fold([e for e in events if e.case_id == case_id])
                if folded is not None:
                    out.append(folded)
            return out

    def case(self, case_id: str, t: datetime | None = None) -> Case | None:
        return next((c for c in self.cases(t) if c.case_id == case_id), None)

    @staticmethod
    def _view(base: Case, events: list[CaseEvent]) -> Case:
        case = base.model_copy(deep=True)
        for e in events:
            if e.case_id == case.case_id:
                apply_event(case, e)
                case.history.append(e)
        case.next_step = next((s.text for s in case.steps if s.state != "done"), None)
        return case

    def append(self, case_id: str, type_: str, data: dict[str, Any], actor: str) -> CaseEvent:
        with self.lock:
            self._seq += 1
            event = CaseEvent(
                case_id=case_id, ts=self.t, seq=self._seq, type=type_, data=data, actor=actor
            )
            self._events.append(event)
            return event

    def record(self, event: CaseEvent) -> None:
        """Agent writes: restamped on the replay clock so rewind and radar see them."""
        self.append(event.case_id, event.type, event.data, event.actor)

    # --- staff actions (same event shapes as app.engine.actions) ---------------------------
    def _open_case(self, case_id: str) -> Case:
        case = self.case(case_id)
        if case is None:
            raise KeyError(case_id)
        if case.status != "open":
            raise FixtureError("case is not open")
        return case

    def dispatch(self, case_id: str, step_id: str | None, to_person: str | None) -> Case:
        with self.lock:
            case = self._open_case(case_id)
            open_steps = [s for s in case.steps if s.state != "done"]
            step = next((s for s in open_steps if s.id == step_id), None) or next(
                iter(open_steps), None
            )
            if step is None:
                raise FixtureError("case has no open step")
            person = to_person or case.owner.person or step.owner
            if not person:
                raise FixtureError("nobody to dispatch to")
            data = {"step_id": step.id, "to": person, "channel": "whatsapp", "mocked": True}
            self.append(case_id, "dispatched", data, "staff")
            if to_person and to_person != case.owner.person:
                self.append(
                    case_id, "assigned", {"team": case.owner.team, "person": to_person}, "staff"
                )
            return self.case(case_id)  # type: ignore[return-value]

    def escalate(self, case_id: str, reason: str) -> Case:
        with self.lock:
            case = self._open_case(case_id)
            data = {
                "from": case.owner.person,
                "team": ESCALATE_TEAM,
                "person": None,
                "reason": reason,
            }
            self.append(case_id, "escalated", data, "staff")
            return self.case(case_id)  # type: ignore[return-value]

    def close(self, case_id: str, reason: str, close_as: str) -> Case:
        with self.lock:
            self._open_case(case_id)
            data = {"reason": reason, "close_as": close_as, "by": "staff"}
            self.append(case_id, "closed", data, "staff")
            return self.case(case_id)  # type: ignore[return-value]

    def verify(self, case_id: str, guest_informed: bool) -> Case:
        with self.lock:
            case = self._open_case(case_id)
            if case.fix_reported_by is None:
                raise FixtureError("no fix reported yet")
            told = any(e.type == "guest_told" for e in case.history)
            if guest_informed and case.guest_line and not told:
                data = {"text": case.guest_line, "by": "staff"}
                self.append(case_id, "guest_told", data, "staff")
            rec = next((r for r in fixtures.cards() if r.card.id == case.card_id), None)
            close_as = rec.card.close_as if rec else "closed"
            return self.close(case_id, "fix verified by staff", close_as)

    def ingest(self, entity_ids: list[str], label: str, source_id: str) -> list[str]:
        """New input becomes evidence on every open case it touches."""
        with self.lock:
            ids = set(entity_ids)
            hit = [c for c in self.cases() if c.status == "open" and ids & set(c.scope_ids)]
            evidence = Evidence(label=label, source_file="input", source_id=source_id)
            for case in hit:
                self.append(
                    case.case_id, "evidence_added", {"evidence": [evidence.model_dump()]}, "staff"
                )
            return [c.case_id for c in hit]


@cache
def get_fixture_state() -> FixtureState:
    return FixtureState()
