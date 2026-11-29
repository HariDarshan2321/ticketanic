"""Property memory: past jobs and closed cases of a unit and its building, derived in code."""

import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.contracts import Case
from app.contracts.common import BERLIN

RECURRENCE_WINDOWS = (30, 90)
GUEST_SLICE = 3
_CATEGORIES: dict[str, str] = {
    "heating": r"heat\w*|boiler|radiator|therme|heizung|chauffage|calefacci\w*|riscaldamento|"
    r"F\.\d\d",
    "plumbing": r"drain\w*|shower|toilet|leak\w*|tap\b|faucet|pipe|plumb\w*|dusche|abfluss|wc\b|"
    r"water (pressure|damage)|hot water|warmwasser",
    "wifi": r"wi-?fi|wlan|router|internet",
    "access": r"lock|keypad|key ?box|battery|batteries|door|schlüssel|schloss|türcode",
    "appliance": r"washing machine|dishwasher|fridge|oven|dryer|waschmaschine|spülmaschine",
    "mould": r"mou?ld|damp|schimmel",
    "pest": r"bed ?bugs?|pest|cockroach|ants\b|schädling\w*",
}
_CATEGORY_RE = {k: re.compile(rf"(?i)\b(?:{v})") for k, v in _CATEGORIES.items()}
_AGAIN = re.compile(
    r"(?i)\b(again|still|back|once more|another time|wieder|noch immer|immer noch|schon wieder|"
    r"encore|toujours|de nouveau|otra vez|de nuevo|todavía|ancora|di nuovo|novamente|"
    r"outra vez|ainda)\b"
)
_MONEY = re.compile(r"(?i)([€$£]\s?\d[\d.,]*|\d[\d.,]*\s?(€|eur\b|euros?\b))")
_PHONE = re.compile(r"\+?\d[\d\s/().-]{7,}\d")
_CODE = re.compile(r"(?i)(code|keybox|key box|pin|schlüssel|türcode)\D{0,20}\d{3,8}")
_ROLE = {
    "Technician": "our technician",
    "Employee": "our field team",
    "Cleaner": "our cleaning team",
}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

_jobs_cache: dict[tuple[str, int], list["HistoryItem"]] = {}


class HistoryItem(BaseModel):
    kind: Literal["job", "case"]
    source_file: str
    source_id: str
    category: str | None = None
    title: str
    done_at: datetime
    by: str | None = None
    by_role: str | None = Field(default=None, description="Technician, Employee, Cleaner, Team.")
    outcome: str | None = None
    minutes: int | None = Field(default=None, description="Scheduled to done, or opened to closed.")
    scope: Literal["unit", "building"] = "unit"


class Recurrence(BaseModel):
    category: str
    count: int
    window_days: int
    last_done_at: datetime
    last_by: str | None = None


class PropertyMemory(BaseModel):
    unit_id: str | None = None
    building_id: str | None = None
    items: list[HistoryItem] = Field(default_factory=list, description="Newest first.")
    recurring: list[Recurrence] = Field(default_factory=list)

    def last_fixed(self, category: str) -> HistoryItem | None:
        return next(
            (i for i in self.items if i.category == category and i.kind == "job"), None
        ) or (next((i for i in self.items if i.category == category), None))

    def recurrence(self, category: str) -> Recurrence | None:
        found = [r for r in self.recurring if r.category == category]
        return min(found, key=lambda r: r.window_days) if found else None

    def counts(self) -> dict[str, int]:
        out: dict[str, int] = defaultdict(int)
        for i in self.items:
            out[i.category or "other"] += 1
        return dict(out)


def reset_cache() -> None:
    _jobs_cache.clear()


def category_of(text: str) -> str | None:
    return next((name for name, rx in _CATEGORY_RE.items() if rx.search(text)), None)


def signals_again(text: str) -> bool:
    return bool(_AGAIN.search(text))


def short_date(d: datetime | date) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]}"


def _people(src: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {
        p["name"]: p.get("type", "") for p in src.get("people.json", {}).values() if "name" in p
    }


def _ts(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=BERLIN)


def _job_item(job: dict[str, Any], people: dict[str, str]) -> HistoryItem | None:
    done = _ts(job.get("finishedAt"))
    if done is None or (job.get("status") or "").lower() != "finished":
        return None
    if job.get("department") == "housekeeping":
        return None
    scheduled = _ts(f"{job['scheduledDate']}T{job.get('scheduledTime') or '00:00'}:00")
    names = job.get("assignees") or []
    by = names[0] if names else None
    minutes = int((done - scheduled).total_seconds() // 60) if scheduled else None
    ref = str(job.get("jobId"))
    return HistoryItem(
        kind="job",
        source_file="cleaning_and_repairs.json",
        source_id=ref,
        category=category_of(f"{job.get('name', '')} {job.get('notes') or ''}"),
        title=job.get("name") or "Maintenance job",
        done_at=done,
        by=by,
        by_role=people.get(by or "") or None,
        outcome=job.get("notes") or None,
        minutes=minutes if minutes is not None and minutes >= 0 else None,
    )


def _unit_jobs(src: dict[str, dict[str, Any]], unit_id: str) -> list[HistoryItem]:
    jobs = src.get("cleaning_and_repairs.json", {})
    key = (unit_id, len(jobs))
    if key not in _jobs_cache:
        people = _people(src)
        rows = (j for j in jobs.values() if j.get("unitResourceId") == unit_id)
        _jobs_cache[key] = [i for j in rows if (i := _job_item(j, people))]
    return _jobs_cache[key]


def _case_unit(case: Case, src: dict[str, dict[str, Any]]) -> str | None:
    units = src.get("units.json", {})
    for sid in case.scope_ids:
        if sid in units:
            return sid
        if unit := (src.get("reservations.json", {}).get(sid) or {}).get("unitResourceId"):
            return unit
    return None


def _case_item(
    case: Case, unit_id: str | None, building_id: str | None, src: Any
) -> HistoryItem | None:
    closed = next((e for e in reversed(case.history) if e.type == "closed"), None)
    opened = next((e for e in case.history if e.type == "opened"), None)
    if case.status == "open" or closed is None or opened is None:
        return None
    same_unit = unit_id is not None and _case_unit(case, src) == unit_id
    same_building = building_id is not None and case.building_id == building_id
    if not (same_unit or same_building):
        return None
    reason = str(closed.data.get("reason") or "").strip()
    how = closed.data.get("close_as") or case.status
    text = " ".join([case.title, *(s.text for s in case.steps)])
    return HistoryItem(
        kind="case",
        source_file="case_events",
        source_id=case.case_id,
        category=category_of(text),
        title=case.title,
        done_at=closed.ts,
        by=case.owner.person,
        by_role="Employee" if case.owner.person else None,
        outcome=f"{how}: {reason}" if reason else str(how),
        minutes=max(0, int((closed.ts - opened.ts).total_seconds() // 60)),
        scope="unit" if same_unit else "building",
    )


def _recurring(items: list[HistoryItem], now: datetime) -> list[Recurrence]:
    out: list[Recurrence] = []
    by_cat: dict[str, list[HistoryItem]] = defaultdict(list)
    for i in items:
        if i.category and i.scope == "unit":
            by_cat[i.category].append(i)
    for cat, rows in by_cat.items():
        for days in RECURRENCE_WINDOWS:
            recent = [r for r in rows if now - timedelta(days=days) <= r.done_at <= now]
            if len(recent) >= 2:
                last = max(recent, key=lambda r: r.done_at)
                out.append(
                    Recurrence(
                        category=cat,
                        count=len(recent),
                        window_days=days,
                        last_done_at=last.done_at,
                        last_by=last.by,
                    )
                )
    return out


def build_memory(
    src: dict[str, dict[str, Any]],
    cases: list[Case],
    unit_id: str | None,
    building_id: str | None,
    now: datetime,
) -> PropertyMemory:
    """Jobs from the data pack, closed cases from the engine: a closing case joins automatically."""
    items = [i for i in (_unit_jobs(src, unit_id) if unit_id else []) if i.done_at <= now]
    items += [
        i for c in cases if (i := _case_item(c, unit_id, building_id, src)) and i.done_at <= now
    ]
    items.sort(key=lambda i: i.done_at, reverse=True)
    return PropertyMemory(
        unit_id=unit_id, building_id=building_id, items=items, recurring=_recurring(items, now)
    )


def sanitise(text: str | None) -> str | None:
    if not text:
        return None
    out = _CODE.sub("", _PHONE.sub("", _MONEY.sub("", text)))
    return re.sub(r"\s{2,}", " ", out).strip(" .;,") or None


def relevant(
    memory: PropertyMemory | None, text: str, limit: int = GUEST_SLICE
) -> list[HistoryItem]:
    """Last items with the same issue category as `text`, newest first."""
    category = category_of(text)
    if memory is None or category is None:
        return []
    return [i for i in memory.items if i.category == category][:limit]


def guest_view(items: list[HistoryItem]) -> list[dict[str, Any]]:
    """What the guest agent may see: dates and roles, never names, costs or contacts."""
    return [
        {
            "date": short_date(i.done_at),
            "issue": sanitise(i.title),
            "done": sanitise(i.outcome),
            "by": _ROLE.get(i.by_role or "", "our team"),
        }
        for i in items
    ]


def repeat_fix(memory: PropertyMemory | None, text: str, now: datetime) -> HistoryItem | None:
    """A fix of the same fault in the last 90 days, when the guest says it is back."""
    if not signals_again(text):
        return None
    cutoff = now - timedelta(days=max(RECURRENCE_WINDOWS))
    return next((i for i in relevant(memory, text, 99) if i.done_at >= cutoff), None)


REPEAT_LINE = {
    "en": "I am sorry it is back. {who} fixed this on {date}, so I am passing it on right away.",
    "de": "Es tut mir leid, dass es wieder auftritt. {who} hat das am {date} behoben, ich gebe es "
    "sofort weiter.",
    "fr": "Désolé que cela revienne. {who} l'a réparé le {date}, je transmets tout de suite.",
    "es": "Lamento que haya vuelto. {who} lo arregló el {date}, lo paso de inmediato.",
    "pt": "Lamento que tenha voltado. {who} resolveu isto a {date}, passo já a quem trata.",
    "it": "Mi dispiace che sia tornato. {who} lo ha risolto il {date}, lo passo subito.",
}
_REPEAT_WHO = {
    "en": {
        "our technician": "Our technician",
        "our field team": "Our field team",
        "our cleaning team": "Our cleaning team",
        "our team": "Our team",
    },
    "de": {
        "our technician": "Unser Techniker",
        "our field team": "Unser Außendienst",
        "our cleaning team": "Unser Reinigungsteam",
        "our team": "Unser Team",
    },
    "fr": {
        "our technician": "Notre technicien",
        "our field team": "Notre équipe terrain",
        "our cleaning team": "Notre équipe de ménage",
        "our team": "Notre équipe",
    },
    "es": {
        "our technician": "Nuestro técnico",
        "our field team": "Nuestro equipo de campo",
        "our cleaning team": "Nuestro equipo de limpieza",
        "our team": "Nuestro equipo",
    },
    "pt": {
        "our technician": "O nosso técnico",
        "our field team": "A nossa equipa de campo",
        "our cleaning team": "A nossa equipa de limpeza",
        "our team": "A nossa equipa",
    },
    "it": {
        "our technician": "Il nostro tecnico",
        "our field team": "Il nostro team sul campo",
        "our cleaning team": "Il nostro team di pulizie",
        "our team": "Il nostro team",
    },
}


def repeat_line(lang: str, item: HistoryItem) -> str:
    lang = lang if lang in REPEAT_LINE else "en"
    role = _ROLE.get(item.by_role or "", "our team")
    return REPEAT_LINE[lang].format(who=_REPEAT_WHO[lang][role], date=short_date(item.done_at))


_REPEAT_RE = re.compile(
    "|".join(
        ".+?".join(re.escape(p) for p in re.split(r"\{(?:who|date)\}", t))
        for t in REPEAT_LINE.values()
    )
)


def is_repeat_line(sentence: str) -> bool:
    return bool(_REPEAT_RE.fullmatch(sentence))


def staff_tip_text(memory: PropertyMemory, category: str) -> str | None:
    """One line for the human on the call: last fix and a replace hint when the fault repeats."""
    last = memory.last_fixed(category)
    if last is None:
        return None
    who = last.by or "unknown"
    what = sanitise(last.outcome) or last.title
    text = f"Last fixed by {who} on {short_date(last.done_at)}: {what}."
    rec = memory.recurrence(category)
    if rec:
        text += f" Same fault {rec.count}x in {rec.window_days} days: consider replacement."
    return text


def tool_view(memory: PropertyMemory, category: str | None = None) -> dict[str, Any]:
    """Staff-side summary for the ops assistant; names are internal so they stay in."""
    items = [i for i in memory.items if category in (None, i.category)]
    return {
        "counts": memory.counts(),
        "recurring": [r.model_dump(mode="json") for r in memory.recurring],
        "items": [
            {
                "kind": i.kind,
                "category": i.category,
                "title": i.title,
                "date": i.done_at.date().isoformat(),
                "by": i.by,
                "outcome": sanitise(i.outcome),
                "minutes": i.minutes,
                "scope": i.scope,
                "source": f"{i.source_file}/{i.source_id}",
            }
            for i in items[:12]
        ],
    }
