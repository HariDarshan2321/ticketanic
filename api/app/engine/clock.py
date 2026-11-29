"""Replay clock (E4): moves t forward by writing due events; live input uses the same `ingest`.

Every read is "as of t" (`ts <= t`), so a rewind needs no deletes.
"""

import threading
import time
from collections.abc import Callable
from datetime import datetime, timedelta

from app.contracts import Event, ReplayEvent, ReplayState
from app.engine.derive import facts_from_event
from app.engine.store import Store, get_store
from app.loader.hierarchy import Hierarchy
from app.loader.pack import Pack, read_pack
from app.replay.situations import SOURCE_FILE, pending_events, situation_refs, to_event
from app.settings import get_settings

# Runs rules + case engine at time t; returns the case ids it changed.
Pipeline = Callable[[Store, datetime], list[str]]

REPLAY_HOURS = 15
DEFAULT_SPEED = 60.0
LIVE_STEP = timedelta(seconds=5)  # bounds pipeline runs when many reads poll


# Escalation deadlines in (after, until].
Timers = Callable[[Store, datetime, datetime], list[datetime]]
# Takes new field replies into the store at t; returns changed case ids.
Drain = Callable[[Store, datetime, set[str]], list[str]]


def _noop(_store: Store, _t: datetime) -> list[str]:
    return []


def _no_timers(_store: Store, _after: datetime, _until: datetime) -> list[datetime]:
    return []


def _no_drain(_store: Store, _t: datetime, _seen: set[str]) -> list[str]:
    return []


class ReplayClock:
    def __init__(
        self,
        store: Store,
        pack: Pack,
        pipeline: Pipeline = _noop,
        speed: float = DEFAULT_SPEED,
        timers: Timers = _no_timers,
        drain: Drain = _no_drain,
        wall: Callable[[], float] = time.monotonic,
        live: bool = False,
    ) -> None:
        self.store = store
        self.pipeline = pipeline
        self.timers = timers
        self.drain = drain
        self._seen: set[str] = set()
        self.hierarchy = Hierarchy.from_pack(pack)
        self.events = pending_events(pack)
        self._context = situation_refs(pack)
        self.start = pack.snapshot
        self.end = pack.snapshot + timedelta(hours=REPLAY_HOURS)
        self.speed = speed
        self._wall = wall
        self.live = live
        self._live_since = wall()
        self._t = self.start
        self._playing_since: float | None = None
        self._written: dict[str, datetime] = self._already_written()
        self._lock = threading.RLock()
        self.lock = self._lock
        self._started = False

    # --- state ----------------------------------------------------------------------------
    def _already_written(self) -> dict[str, datetime]:
        rows = self.store.query(
            "SELECT source_id, min(ts) AS ts FROM events WHERE source_file = {f:String} "
            "GROUP BY source_id",
            {"f": SOURCE_FILE},
        )
        return {r["source_id"]: r["ts"] for r in rows}

    @property
    def t(self) -> datetime:
        """The time the store has been brought up to (use this, not now(), for writes)."""
        return self._t

    @property
    def playing(self) -> bool:
        return self._playing_since is not None

    def now(self) -> datetime:
        if self._playing_since is None:
            if self.live:
                return min(self.end, self._t + timedelta(seconds=self._wall() - self._live_since))
            return self._t
        elapsed = (self._wall() - self._playing_since) * self.speed
        return min(self.end, self._t + timedelta(seconds=elapsed))

    def state(self) -> ReplayState:
        with self._lock:
            self.tick()
            t = self._t
            events = [
                e.model_copy(
                    update={"fired": e.event_id in self._written and self._written[e.event_id] <= t}
                )
                for e in self.events
            ]
            return ReplayState(
                t=t,
                start=self.start,
                end=self.end,
                playing=self.playing,
                speed=self.speed,
                events=events,
            )

    # --- commands -------------------------------------------------------------------------
    def ensure_started(self) -> None:
        with self._lock:
            if not self._started:
                self._started = True
                self.pipeline(self.store, self._t)

    def tick(self) -> None:
        """Catch up to wall-clock time: replay speed while playing, 1x when live."""
        with self._lock:
            if self._playing_since is None and self.live:
                target = self.now()
                if target - self._t >= LIVE_STEP:
                    self._live_since = self._wall()
                    self._advance(target)
            elif self._playing_since is not None:
                target = self.now()
                self._playing_since = self._wall()
                self._advance(target)
                if target >= self.end:
                    self._playing_since = None

    def set(self, t: datetime) -> ReplayState:
        with self._lock:
            self.ensure_started()
            self.tick()
            t = max(self.start, min(self.end, t))
            if t > self._t:
                self._advance(t)
            else:
                self._t = t
            if self._playing_since is not None:
                self._playing_since = self._wall()
            self._live_since = self._wall()
            return self.state()

    def play(self, on: bool) -> ReplayState:
        with self._lock:
            self.ensure_started()
            self.tick()
            self._playing_since = self._wall() if on and self._t < self.end else None
            self._live_since = self._wall()
            return self.state()

    def fire(self, event_id: str) -> ReplayState:
        with self._lock:
            self.ensure_started()
            self.tick()
            item = next((e for e in self.events if e.event_id == event_id), None)
            if item is None or not item.conditional:
                raise ValueError("fire needs a conditional event_id")
            if event_id not in self._written:
                ts = max(item.at, self._t)
                self._write(item, ts)
                if ts <= self._t:
                    self.pipeline(self.store, ts)
            return self.state()

    def ingest(self, event: Event) -> list[str]:
        """Write one event (live input or replay) and run the pipeline at its time."""
        with self._lock:
            self.store.insert_events([event])
            facts = facts_from_event(event, self.store.next_seq(2))
            self.store.insert_facts(facts)
            if event.ts <= self._t:
                return self.pipeline(self.store, event.ts)
            return []

    # --- internals ------------------------------------------------------------------------
    def _write(self, item: ReplayEvent, ts: datetime) -> None:
        context = next((ids for p, ids in self._context.items() if item.event_id.startswith(p)), [])
        event = to_event(item, ts, self.store.next_seq(), self.hierarchy, context)
        self.store.insert_events([event])
        self.store.insert_facts(facts_from_event(event, self.store.next_seq(2)))
        self._written[item.event_id] = ts

    def _advance(self, target: datetime) -> None:
        previous = self._t
        due = [
            e
            for e in self.events
            if not e.conditional and e.event_id not in self._written and previous < e.at <= target
        ]
        for item in due:
            self._write(item, item.at)
        # Fired "If" events written ahead of the clock become visible now too.
        moments = {ts for ts in self._written.values() if previous < ts <= target} | {target}
        moments |= set(self.timers(self.store, previous, target))
        done: set[datetime] = set()
        while pending := sorted(m for m in moments if m not in done):
            moment = pending[0]
            self._t = moment
            self.pipeline(self.store, moment)
            done.add(moment)
            # Escalation deadlines set by this run (or earlier) must fire at their own time.
            moments |= set(self.timers(self.store, moment, target))
        self._t = target

    def refresh(self) -> list[str]:
        """Start, catch up while playing, and take in new WhatsApp replies at the current time."""
        with self._lock:
            self.ensure_started()
            self.tick()
            changed = self.drain(self.store, self._t, self._seen)
            if changed:
                changed += self.pipeline(self.store, self._t)
            return changed


_clock: ReplayClock | None = None
_clock_lock = threading.Lock()


def get_clock() -> ReplayClock:
    """One clock per process; the API must run with a single worker (seq is per process)."""
    global _clock
    with _clock_lock:
        if _clock is None:
            from app.engine.actions import drain_field_events
            from app.engine.pipeline import run_pipeline, timers

            pack = read_pack(get_settings().data_dir)
            _clock = ReplayClock(
                get_store(),
                pack,
                pipeline=run_pipeline,
                timers=timers,
                drain=drain_field_events,
                live=get_settings().live_clock_enabled,
            )
        return _clock
