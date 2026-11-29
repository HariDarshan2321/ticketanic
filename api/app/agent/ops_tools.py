"""Ops assistant tools over the same engine/fixture functions the routers call."""

import json
import logging
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from app import fixtures
from app.agent import learn, ops_drafts
from app.agent import ops_names as names
from app.agent.lookups import _on_duty_score
from app.agent.ops_memory import get_memory_store, sanitize
from app.agent.ops_ui import SourceRegistry
from app.agent.property_memory import build_memory, tool_view
from app.contracts import ApprovalRequest, Case, CaseEvent, Owner, SessionUser
from app.engine.mask import mask_record, mask_text
from app.settings import SNAPSHOT_AT, get_settings

log = logging.getLogger("ticketanic.ops")

READ_TOOLS = (
    "list_cases",
    "get_case",
    "get_unit_history",
    "get_draft_card",
    "who_is_on_call",
    "search_kb",
    "remember",
)
WRITE_TOOLS = (
    "assign_owner",
    "dispatch",
    "escalate",
    "add_note",
    "close_case",
    "approve_kb_fix",
    "message_building_guests",
)
CASE_ID = re.compile(r"\bc-[0-9a-f]{6,}\b")

_STR = {"type": "string"}
DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "list_cases",
        "description": "Open cases, most urgent first. All filters optional.",
        "parameters": {
            "type": "object",
            "properties": {
                "lane": {"type": "string", "enum": ["above", "below"]},
                "priority": {"type": "string", "enum": ["urgent", "high", "medium", "low"]},
                "team": _STR,
                "overdue": {"type": "boolean"},
            },
        },
    },
    {
        "name": "get_case",
        "description": "Full case: steps, owner, evidence, guest line, SLA.",
        "parameters": {"type": "object", "properties": {"case_id": _STR}, "required": ["case_id"]},
    },
    {
        "name": "get_unit_history",
        "description": (
            "Cleanings, repairs and maintenance jobs (dates, who, outcome, notes) and past cases "
            "for the unit of a case or a unit. Use for 'was it cleaned before', 'last repair'. "
            "The 'memory' field summarises closed repairs and cases: who fixed what, minutes to "
            "done, and faults that repeat."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "unit_or_case_id": _STR,
                "kinds": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["cleaning", "repair"]},
                },
            },
            "required": ["unit_or_case_id"],
        },
    },
    {
        "name": "get_draft_card",
        "description": "Show a draft playbook card (not approved yet) by its draft id.",
        "parameters": {
            "type": "object",
            "properties": {"draft_id": _STR},
            "required": ["draft_id"],
        },
    },
    {
        "name": "who_is_on_call",
        "description": "Who is on duty in a team at a time (ISO, default now).",
        "parameters": {
            "type": "object",
            "properties": {"team": _STR, "at": _STR},
            "required": ["team"],
        },
    },
    {
        "name": "search_kb",
        "description": "Search knowledge entries and pending knowledge fixes.",
        "parameters": {"type": "object", "properties": {"query": _STR}, "required": ["query"]},
    },
    {
        "name": "remember",
        "description": (
            "Save a lasting preference or note about how this staff member works. No confirmation "
            "needed. Never include codes, phone numbers or guest addresses."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "text": _STR,
                "kind": {"type": "string", "enum": ["preference", "note"]},
                "case_id": _STR,
            },
            "required": ["text"],
        },
    },
    {
        "name": "assign_owner",
        "description": "Make a person the owner of a case. Needs staff confirmation.",
        "parameters": {
            "type": "object",
            "properties": {"case_id": _STR, "person": _STR},
            "required": ["case_id", "person"],
        },
    },
    {
        "name": "dispatch",
        "description": "Send the current step to the owner by WhatsApp. Needs confirmation.",
        "parameters": {"type": "object", "properties": {"case_id": _STR}, "required": ["case_id"]},
    },
    {
        "name": "escalate",
        "description": "Escalate a case to the team lead. Needs confirmation.",
        "parameters": {"type": "object", "properties": {"case_id": _STR}, "required": ["case_id"]},
    },
    {
        "name": "add_note",
        "description": "Add a staff note to a case. Needs confirmation.",
        "parameters": {
            "type": "object",
            "properties": {"case_id": _STR, "text": _STR},
            "required": ["case_id", "text"],
        },
    },
    {
        "name": "close_case",
        "description": "Close a case. outcome: prevented or closed. Needs confirmation.",
        "parameters": {
            "type": "object",
            "properties": {
                "case_id": _STR,
                "outcome": {"type": "string", "enum": ["prevented", "closed"]},
            },
            "required": ["case_id", "outcome"],
        },
    },
    {
        "name": "approve_kb_fix",
        "description": "Approve a pending knowledge fix by its entry id. Needs confirmation.",
        "parameters": {"type": "object", "properties": {"rev_id": _STR}, "required": ["rev_id"]},
    },
    {
        "name": "message_building_guests",
        "description": (
            "Send one message to every guest staying now in a building, e.g. building "
            "'Lindenhof front building'. Needs confirmation."
        ),
        "parameters": {
            "type": "object",
            "properties": {"building": _STR, "text": _STR},
            "required": ["building", "text"],
        },
    },
]


class ToolError(Exception):
    """Shown to the model and the user as a plain sentence."""


@dataclass
class ToolOutcome:
    result: str
    label: str
    ok: bool = True
    case_id: str | None = None


# --- data access: fixtures (in-process overlay) or the replay engine ---------------------------
_OVERLAY: dict[str, Case] = {}


def reset_fixture_state() -> None:
    _OVERLAY.clear()


def _real() -> bool:
    return not get_settings().use_fixtures


def _now() -> datetime:
    if not _real():
        return SNAPSHOT_AT
    from app.engine.clock import get_clock

    clock = get_clock()
    clock.refresh()
    return clock.state().t


def all_cases() -> list[Case]:
    if not _real():
        return [_OVERLAY.get(c.case_id) or c for c in fixtures.cases()]
    from app.engine.cases import cases_at, masked
    from app.engine.clock import get_clock

    return [masked(c) for c in cases_at(get_clock().store, _now())]


def find_case(case_id: str) -> Case:
    if not _real():
        found = _OVERLAY.get(case_id) or fixtures.case(case_id)
        if found is None:
            raise ToolError(f"There is no case {case_id}.")
        return found.model_copy(deep=True)
    from app.engine.actions import case_at
    from app.engine.cases import masked

    try:
        return masked(case_at(_clock().store, case_id, _now()))
    except KeyError as exc:
        raise ToolError(f"There is no case {case_id}.") from exc


def _clock():
    from app.engine.clock import get_clock

    return get_clock()


def _engine_write(case_id: str, action: Callable[..., Any]) -> Any:
    from app.engine.actions import ActionError

    clock = _clock()
    clock.refresh()
    with clock.lock:
        try:
            result = action(clock.store, case_id, clock.t)
        except KeyError as exc:
            raise ToolError(f"There is no case {case_id}.") from exc
        except ActionError as exc:
            raise ToolError(f"That did not work: {exc}.") from exc
        clock.pipeline(clock.store, clock.t)
    return result


def _fixture_append(case: Case, type_: str, data: dict[str, Any], actor: str) -> Case:
    seq = max((e.seq for e in case.history), default=0) + 1
    case.history.append(
        CaseEvent(case_id=case.case_id, ts=SNAPSHOT_AT, seq=seq, type=type_, data=data, actor=actor)
    )
    _OVERLAY[case.case_id] = case
    return case


def people() -> dict[str, dict[str, Any]]:
    return fixtures.sources().get("people.json", {})


def _teams() -> dict[str, str]:
    return {k: p["name"] for k, p in people().items() if p.get("type") == "Team"}


def person_team(name: str) -> str | None:
    teams = _teams()
    for p in people().values():
        if p.get("type") == "Employee" and p.get("name", "").lower() == name.lower():
            return teams.get(p.get("parent") or "")
    return None


def _canonical_person(name: str) -> str | None:
    return next(
        (
            p["name"]
            for p in people().values()
            if p.get("type") == "Employee" and p.get("name", "").lower() == name.strip().lower()
        ),
        None,
    )


def _brief(case: Case) -> dict[str, Any]:
    return {
        "case_id": case.case_id,
        "title": case.title,
        "priority": case.priority,
        "lane": case.lane,
        "status": case.status,
        "owner": case.owner.person or f"the {names.team_name(case.owner.team)} team",
        "team": names.team_name(case.owner.team),
        **names.case_place(case),
        "due_at": case.due_at.isoformat() if case.due_at else None,
        "next_step": case.next_step,
    }


def dispatch_target(case: Case) -> str | None:
    step = next((s for s in case.steps if s.state != "done"), None)
    return case.owner.person or (step.owner if step else None)


@dataclass
class OpsTools:
    """One conversation's tools; `seen` holds every id a tool returned or the user opened."""

    user: SessionUser
    seen: set[str] = field(default_factory=set)
    sources: SourceRegistry = field(default_factory=SourceRegistry)
    risk: dict[str, tuple[str, str]] = field(default_factory=dict)
    last_list: list[str] = field(default_factory=list)
    searched: int = 0

    @property
    def actor(self) -> str:
        return f"{self.user.name} via ops assistant"

    def _known_case(self, case_id: str) -> Case:
        case_id = (case_id or "").strip()
        if case_id not in self.seen:
            raise ToolError(
                f"I have not looked up case {case_id or '(none)'} yet. List or open it first."
            )
        return find_case(case_id)

    def _track(self, case: Case) -> int | None:
        text = f"{case.title} {case.next_step or ''} {case.guest_line or ''}"
        self.risk[case.case_id] = (case.priority, text)
        return self.sources.add("case", case.case_id, case.title, case.case_id)

    # --- reads --------------------------------------------------------------------------------
    def list_cases(
        self,
        lane: str | None = None,
        priority: str | None = None,
        team: str | None = None,
        overdue: bool | None = None,
    ) -> ToolOutcome:
        now = _now()
        order = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
        found = [c for c in all_cases() if c.status == "open"]
        if lane:
            found = [c for c in found if c.lane == lane]
        if priority:
            found = [c for c in found if c.priority == priority]
        if team:
            found = [c for c in found if team.lower() in c.owner.team.lower()]
        if overdue:
            found = [c for c in found if c.due_at and c.due_at < now]
        found.sort(key=lambda c: (order[c.priority], c.due_at or now, c.case_id))
        self.seen.update(c.case_id for c in found)
        self.searched = max(self.searched, len(found))
        rows = [{**_brief(c), "src": self._track(c)} for c in found[:10]]
        self.last_list = [r["case_id"] for r in rows]
        return ToolOutcome(
            json.dumps({"now": now.isoformat(), "count": len(found), "cases": rows}),
            f"Listed {len(found)} open case{'s' if len(found) != 1 else ''}",
        )

    def get_case(self, case_id: str) -> ToolOutcome:
        case = find_case((case_id or "").strip())
        self.seen.add(case.case_id)
        evidence = []
        for e in case.evidence[:8]:
            ref = f"{e.source_file}/{e.source_id}"
            n = self.sources.add("evidence", ref, e.label, case.case_id)
            evidence.append({"src": n, "label": e.label, "ref": ref})
        data = {
            **_brief(case),
            "src": self._track(case),
            "steps": [s.model_dump() for s in case.steps],
            "guest_line": case.guest_line,
            "escalate_at": case.escalate_at.isoformat() if case.escalate_at else None,
            "evidence": evidence,
            "recent_events": [
                {"type": e.type, "actor": e.actor, "data": e.data} for e in case.history[-5:]
            ],
            **self._card_status(case),
        }
        return ToolOutcome(
            json.dumps(data, default=str), f"Looked up case {case.case_id}", True, case.case_id
        )

    @staticmethod
    def _card_status(case: Case) -> dict[str, Any]:
        if case.card_id:
            return {}
        out: dict[str, Any] = {
            "no_card": "No active playbook card matched this case. Say so plainly."
        }
        draft = ops_drafts.draft_for(f"{case.title} {case.guest_line or ''}")
        if draft:
            out["draft_card"] = {
                "draft_id": draft["id"],
                "needs_approval": True,
                "instruction": "Say a draft card exists but needs approval, and offer to show it.",
            }
        return out

    def get_draft_card(self, draft_id: str) -> ToolOutcome:
        draft = ops_drafts.draft_by_id((draft_id or "").strip())
        if draft is None:
            raise ToolError("There is no draft card with that id.")
        n = self.sources.add("record", f"draft/{draft['id']}", f"Draft card: {draft['id']}")
        data = {
            "src": n,
            "draft_id": draft["id"],
            "status": "draft, needs approval before it can be used",
            "owner_team": names.team_name(draft.get("owner_team")),
            "steps": draft.get("steps") or [],
        }
        return ToolOutcome(json.dumps(data), f"Draft card {draft['id']}")

    def get_unit_history(self, unit_or_case_id: str, kinds: list[str] | None = None) -> ToolOutcome:
        ident = (unit_or_case_id or "").strip()
        case: Case | None = None
        if ident.startswith("c-"):
            case = self._known_case(ident)
            unit_id = names.unit_of(case)
        else:
            unit_id = ident if ident in names.records()["units.json"] else None
        if not unit_id:
            raise ToolError("I cannot tell which unit that is, so I have no history for it.")
        where = names.place(unit_id)
        jobs = names.unit_jobs(unit_id, kinds if isinstance(kinds, list) else None)
        shown = {f"{e.source_file}/{e.source_id}" for e in (case.evidence if case else [])}
        today = _now().date().isoformat()
        rows, refs = [], []
        for j in jobs[-12:]:
            ref = f"cleaning_and_repairs.json/{j['jobId']}"
            src = self.sources.add("record", ref, f"{j.get('name')} ({j.get('scheduledDate')})")
            rows.append(
                {
                    "src": src,
                    "kind": names.kinds_of(j.get("department")),
                    "what": j.get("name"),
                    "date": j.get("scheduledDate"),
                    "time": j.get("scheduledTime"),
                    "status": j.get("statusName") or j.get("status"),
                    "finished_at": j.get("finishedAt"),
                    "upcoming": (j.get("scheduledDate") or "") > today,
                    "who": ", ".join(j.get("assignees") or []),
                    "notes": j.get("notes"),
                }
            )
            if ref in shown:
                refs.append(ref)
        past = []
        for c in all_cases():
            if (case and c.case_id == case.case_id) or names.unit_of(c) != unit_id:
                continue
            self.seen.add(c.case_id)
            past.append(
                {"case_id": c.case_id, "title": c.title, "status": c.status, "src": self._track(c)}
            )
        data = {
            **where,
            "case_id": case.case_id if case else None,
            "jobs": rows,
            "past_cases": past[:5],
            "memory": self._memory(unit_id, where),
            "shown_refs": refs,
            "note": None if rows else "No cleaning or repair records for this unit in the data.",
        }
        label = (
            f"{where.get('unit', 'Unit')} history: {len(rows)} job{'s' if len(rows) != 1 else ''}"
        )
        return ToolOutcome(json.dumps(data), label, True, case.case_id if case else None)

    def _memory(self, unit_id: str, where: dict[str, str]) -> dict[str, Any]:
        recs = names.records()
        building = next((c.building_id for c in all_cases() if names.unit_of(c) == unit_id), None)
        mem = build_memory(recs, all_cases(), unit_id, building, _now())
        view = tool_view(mem)
        for row in view["items"]:
            ref = row["source"].split("/", 1)[1]
            if row["kind"] == "case":
                row["src"] = self.sources.add("case", ref, row["title"], ref)
            else:
                row["src"] = self.sources.add("record", row["source"], row["title"])
        return view

    def who_is_on_call(self, team: str, at: str | None = None) -> ToolOutcome:
        try:
            when = datetime.fromisoformat(at) if at else _now()
        except ValueError as exc:
            raise ToolError(f"I could not read the time {at}.") from exc
        if when.tzinfo is None:
            when = when.replace(tzinfo=SNAPSHOT_AT.tzinfo)
        teams = {k: v for k, v in _teams().items() if (team or "").lower() in v.lower()}
        if not teams:
            raise ToolError(f"I know no team called {team}. Teams: {', '.join(_teams().values())}.")
        rows = []
        for p in people().values():
            if p.get("parent") in teams and p.get("status", "active") == "active":
                availability = (p.get("attributes") or {}).get("availability") or ""
                score = _on_duty_score(availability, when)
                if score > 0:
                    rows.append((score, p["name"], teams[p["parent"]], availability))
        rows.sort(key=lambda r: -r[0])
        ids = {p["name"]: k for k, p in people().items()}
        result = [
            {
                "name": n,
                "team": t,
                "availability": a,
                "src": self.sources.add("record", f"people.json/{ids.get(n, n)}", f"{n} ({t})"),
            }
            for _, n, t, a in rows[:3]
        ]
        label = f"On call: {rows[0][1]}" if rows else "Nobody found on call"
        return ToolOutcome(json.dumps({"at": when.isoformat(), "on_call": result}), label)

    def search_kb(self, query: str) -> ToolOutcome:
        words = [w for w in re.findall(r"\w+", (query or "").lower()) if len(w) > 2]
        hits = []
        for entry_id, raw in fixtures.sources().get("knowledge.json", {}).items():
            rev = raw.get("latestRevision") or {}
            text = f"{rev.get('title', '')} {rev.get('body', '')}"
            if not words or any(w in text.lower() for w in words):
                hits.append(
                    {
                        "src": self.sources.add("kb", entry_id, rev.get("title") or entry_id),
                        "entry_id": entry_id,
                        "title": rev.get("title"),
                        "body": rev.get("body", "")[:300],
                    }
                )
        pending = []
        for fix in learn.list_kb_fixes(learn.get_kb_store(), "pending"):
            text = f"{fix.current.title} {fix.reason}"
            if not words or any(w in text.lower() for w in words):
                pending.append(
                    {
                        "src": self.sources.add("kb", fix.entry_id, fix.current.title),
                        "rev_id": fix.entry_id,
                        "title": fix.current.title,
                        "reason": fix.reason,
                    }
                )
                self.seen.add(fix.entry_id)
        return ToolOutcome(
            json.dumps({"entries": hits[:5], "pending_fixes": pending[:5]}),
            f"Searched knowledge for “{query}”",
        )

    def remember(
        self, text: str, kind: str = "preference", case_id: str | None = None
    ) -> ToolOutcome:
        clean = sanitize(text)
        if len(clean.replace("[removed]", "").strip()) < 3:
            raise ToolError("I do not store codes, phone numbers or addresses.")
        kind = kind if kind in ("preference", "note") else "note"
        cid = case_id if case_id in self.seen else None
        item = get_memory_store().add(self.user.name, kind, clean, cid)
        return ToolOutcome(json.dumps({"saved": item.id, "text": clean}), "Noted for next time")

    # --- writes: `plan_*` checks and phrases the confirmation, `run_*` executes ----------------
    def plan(self, name: str, args: dict[str, Any]) -> tuple[dict[str, str], str, str | None]:
        """Validate a write before asking; returns (clean args, confirmation prompt, case id)."""
        if name == "approve_kb_fix":
            rev = str(args.get("rev_id", "")).strip()
            fix = self._pending_fix(rev)
            return {"rev_id": rev}, f"Approve the knowledge fix for “{fix.current.title}”?", None
        if name == "message_building_guests":
            return _plan_broadcast(args)
        case = self._known_case(str(args.get("case_id", "")))
        if case.status != "open" and name != "add_note":
            raise ToolError(f"Case {case.case_id} is already {case.status}.")
        cid, title = case.case_id, case.title
        if name == "assign_owner":
            person = _canonical_person(str(args.get("person", "")))
            if person is None:
                raise ToolError(f"I do not know a person called {args.get('person')}.")
            return (
                {"case_id": cid, "person": person},
                f"Assign {person} as owner of “{title}”?",
                cid,
            )
        if name == "dispatch":
            person = dispatch_target(case)
            if person is None:
                raise ToolError(f"Case {cid} has nobody to dispatch to. Assign an owner first.")
            return (
                {"case_id": cid, "person": person},
                f"Dispatch {person} for “{title}” by WhatsApp?",
                cid,
            )
        if name == "escalate":
            return {"case_id": cid}, f"Escalate “{title}” to the team lead?", cid
        if name == "add_note":
            text = mask_text(str(args.get("text", "")).strip())[:500]
            if not text:
                raise ToolError("The note is empty.")
            return {"case_id": cid, "text": text}, f"Add this note to “{title}”: “{text}”?", cid
        if name == "close_case":
            outcome = str(args.get("outcome", "closed"))
            if outcome not in ("prevented", "closed"):
                raise ToolError("Outcome must be prevented or closed.")
            return (
                {"case_id": cid, "outcome": outcome},
                f"Close “{title}” as {outcome}?",
                cid,
            )
        raise ToolError(f"Unknown action {name}.")

    def _pending_fix(self, rev_id: str):
        if rev_id not in self.seen:
            raise ToolError(f"I have not seen knowledge fix {rev_id or '(none)'}. Search first.")
        fix = next(
            (
                f
                for f in learn.list_kb_fixes(learn.get_kb_store(), "pending")
                if f.entry_id == rev_id
            ),
            None,
        )
        if fix is None:
            raise ToolError(f"There is no pending knowledge fix {rev_id}.")
        return fix

    def run(self, name: str, args: dict[str, str]) -> ToolOutcome:
        if name == "approve_kb_fix":
            request = ApprovalRequest(action="approve", approver=self.user.name)
            try:
                rev = learn.review_kb_fix(learn.get_kb_store(), args["rev_id"], request)
            except (LookupError, ValueError) as exc:
                raise ToolError(f"That did not work: {exc}.") from exc
            return ToolOutcome(
                json.dumps({"approved": rev.entry_id, "by": rev.approved_by}),
                "Approved knowledge fix",
            )
        if name == "message_building_guests":
            return _run_broadcast(args, self.user.name)
        cid = args["case_id"]
        handler: Callable[[str, dict[str, str]], str] = getattr(self, f"_run_{name}")
        label = handler(cid, args)
        return ToolOutcome(json.dumps({"done": label, "case_id": cid}), label, True, cid)

    def _run_assign_owner(self, cid: str, args: dict[str, str]) -> str:
        person, team = args["person"], person_team(args["person"]) or "unknown"
        if _real():
            from app.engine import actions

            _engine_write(cid, lambda s, c, t: actions.assign(s, c, t, person, team, self.actor))
        else:
            case = find_case(cid)
            case.owner = Owner(team=team, person=person)
            _fixture_append(case, "assigned", {"team": team, "person": person}, self.actor)
        return f"Assigned {person}"

    def _run_dispatch(self, cid: str, args: dict[str, str]) -> str:
        person = args["person"]
        if _real():
            from app.engine import actions

            _engine_write(cid, lambda s, c, t: actions.dispatch(s, c, t, None, person, self.actor))
        else:
            case = find_case(cid)
            step = next((s for s in case.steps if s.state != "done"), None)
            if step is None:
                raise ToolError("That did not work: case has no open step.")
            step.state = "sent"
            data = {"step_id": step.id, "to": person, "channel": "whatsapp", "mocked": True}
            _fixture_append(case, "dispatched", data, self.actor)
        return f"Dispatched {person}"

    def _run_escalate(self, cid: str, args: dict[str, str]) -> str:
        reason = "escalated by staff via ops assistant"
        if _real():
            from app.engine import actions

            _engine_write(cid, lambda s, c, t: actions.escalate(s, c, t, reason, self.actor))
        else:
            case = find_case(cid)
            previous = case.owner.person
            case.owner = Owner(team="property_management_lead")
            _fixture_append(case, "escalated", {"from": previous, "reason": reason}, self.actor)
        return f"Escalated case {cid}"

    def _run_add_note(self, cid: str, args: dict[str, str]) -> str:
        text = args["text"]
        if _real():
            from app.engine import actions

            _engine_write(cid, lambda s, c, t: actions.add_note(s, c, t, text, self.actor))
        else:
            case = find_case(cid)
            note = {"label": f"Note: {text}", "source_file": "note", "source_id": self.actor}
            _fixture_append(case, "evidence_added", {"evidence": [note]}, self.actor)
        return f"Added a note to {cid}"

    def _run_close_case(self, cid: str, args: dict[str, str]) -> str:
        outcome, reason = args["outcome"], "closed by staff via ops assistant"
        if _real():
            from app.engine import actions

            _engine_write(cid, lambda s, c, t: actions.close(s, c, t, reason, outcome, self.actor))
        else:
            case = find_case(cid)
            case.status = outcome  # type: ignore[assignment]
            data = {"reason": reason, "close_as": outcome, "by": self.actor}
            _fixture_append(case, "closed", data, self.actor)
        return f"Closed case {cid} as {outcome}"

    def read(self, name: str, args: dict[str, Any]) -> ToolOutcome:
        if name not in READ_TOOLS:
            raise ToolError(f"Unknown tool {name}.")
        method: Callable[..., ToolOutcome] = getattr(self, name)
        try:
            return method(**args)
        except TypeError as exc:
            raise ToolError(f"Wrong arguments for {name}.") from exc


# Building broadcast: delivery to Booking.com / Airbnb is mocked, the guest chat log is real.
_FILLER = {"the", "in", "of", "building", "house", "haus"}


def _pack() -> dict[str, list[dict[str, Any]]]:
    if not _real():
        return {k: list(v.values()) for k, v in fixtures.sources().items()}
    from app.loader.pack import read_pack

    pack = read_pack(get_settings().data_dir)
    return {k: pack[k] for k in ("properties.json", "units.json", "reservations.json")}


def _building_name(prop_name: str | None, units: list[dict[str, Any]]) -> str:
    # Buildings carry no name in the pack; units say "Front building, 1st floor, ...".
    where = {
        str((u.get("profile") or {}).get("locationInBuilding") or "").split(",")[0].strip()
        for u in units
    }
    part = where.pop().lower() if len(where) == 1 else ""
    part = part if "building" in part else ""
    return " ".join(x for x in (prop_name, part) if x)


def _buildings(src: dict[str, list[dict[str, Any]]]) -> dict[str, tuple[str, list[str]]]:
    """Building id -> (display name, unit ids)."""
    props = src.get("properties.json", [])
    by_pms = {r.get("pmsId"): r for r in props}
    out: dict[str, tuple[str, list[str]]] = {}
    for b in props:
        if b.get("layer") != "building":
            continue
        units = [u for u in src.get("units.json", []) if u.get("parent") == b.get("pmsId")]
        prop = (by_pms.get(b.get("parent")) or {}).get("profile") or {}
        name = _building_name(prop.get("name"), units) or b["resourceId"]
        out[b["resourceId"]] = (name, [u["resourceId"] for u in units])
    return out


def _match_building(query: str, buildings: dict[str, tuple[str, list[str]]]) -> str:
    q = query.strip().lower()
    if q in buildings:
        return q
    words = [w for w in re.findall(r"\w+", q) if w not in _FILLER]
    hits = [
        b for b, (name, _) in buildings.items() if words and all(w in name.lower() for w in words)
    ]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        known = ", ".join(sorted(n for n, _ in buildings.values()))
        raise ToolError(f"I know no building called {query}. Buildings: {known}.")
    names_ = ", ".join(buildings[h][0] for h in hits)
    raise ToolError(f"{query} matches several buildings: {names_}. Which one?")


def _staying(src: dict[str, list[dict[str, Any]]], units: list[str]) -> list[dict[str, Any]]:
    today = _now().date().isoformat()
    return [
        r
        for r in src.get("reservations.json", [])
        if r.get("unitResourceId") in units
        and r.get("lifecycleState") != "cancelled"
        and str(r.get("arrivalDate")) <= today <= str(r.get("departureDate"))
    ]


def _plan_broadcast(args: dict[str, Any]) -> tuple[dict[str, str], str, None]:
    text = mask_text(str(args.get("text", "")).strip())[:500]
    if not text:
        raise ToolError("The message is empty.")
    src = _pack()
    buildings = _buildings(src)
    bid = _match_building(str(args.get("building", "")), buildings)
    name, units = buildings[bid]
    guests = _staying(src, units)
    if not guests:
        raise ToolError(f"Nobody is staying in {name} right now.")
    counts: dict[str, int] = {}
    for r in guests:
        channel = channel_label(r.get("channelName"))
        counts[channel] = counts.get(channel, 0) + 1
    by_channel = ", ".join(f"{n} {ch}" for ch, n in counts.items())
    prompt = f"Send this to {len(guests)} guests in {name} ({by_channel}): “{text}”?"
    return {"building_id": bid, "text": text}, prompt, None


def _run_broadcast(args: dict[str, str], staff: str) -> ToolOutcome:
    from app.agent.context import (
        EngineContextProvider,
        FixtureContextProvider,
        get_context_provider,
    )
    from app.contracts import Event

    src = _pack()
    buildings = _buildings(src)
    if args["building_id"] not in buildings:
        raise ToolError("I cannot find that building any more.")
    name, units = buildings[args["building_id"]]
    provider = get_context_provider()
    sent = []
    for r in _staying(src, units):
        channel = channel_label(r.get("channelName"))
        event = Event(
            ts=_now(),
            seq=provider.next_seq(),
            kind="bot_msg",
            entity_ids=[r["resourceId"], r["unitResourceId"]],
            payload={"text": args["text"], "channel": channel, "delivery": "mocked"},
            source_file=f"live:{channel}",
            source_id=f"broadcast:{args['building_id']}",
            actor=staff,
        )
        # run() is sync but called inside the event loop, so use the providers' sync write paths.
        if isinstance(provider, EngineContextProvider):
            provider._log_event(event)
        elif isinstance(provider, FixtureContextProvider):
            provider.events.append(event)
        sent.append({"guest": (r.get("guest") or {}).get("firstName"), "channel": channel})
    label = f"Sent to {len(sent)} guests in {name}"
    return ToolOutcome(json.dumps({"done": label, "sent": sent, "delivery": "mocked"}), label)


_CHANNELS = {"bookingcom": "Booking.com", "airbnbofficial": "Airbnb", "airbnb": "Airbnb"}


def channel_label(raw: str | None) -> str:
    """Booking channel as staff say it; unknown ids pass through."""
    if not raw:
        return "direct"
    return _CHANNELS.get(raw.lower(), raw)


def safe_result(text: str) -> str:
    """Tool output for the model: codes masked in every string."""
    try:
        return json.dumps(mask_record(json.loads(text)), ensure_ascii=False)
    except ValueError:
        return mask_text(text)
