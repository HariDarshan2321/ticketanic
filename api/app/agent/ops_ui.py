"""UI actions and numbered sources, derived from tool calls and results only."""

import json
import re
from typing import Any

from app.contracts import OpsSource, UiAction

MAX_SOURCES = 14
MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
READ_EVIDENCE = 3
FILTER_KEYS = ("lane", "priority", "team", "overdue")
HIGHLIGHT_CARDS = 5
_WRITE_TARGET = {"assign_owner": "owner", "escalate": "owner", "dispatch": "steps"}


class SourceRegistry:
    """Numbers records as tools return them; only these numbers may be cited."""

    def __init__(self) -> None:
        self.items: dict[tuple[str, str], OpsSource] = {}

    def add(self, kind: str, ref: str, label: str, case_id: str | None = None) -> int | None:
        key = (kind, ref)
        if key not in self.items:
            if len(self.items) >= MAX_SOURCES:
                return None
            self.items[key] = OpsSource(
                n=len(self.items) + 1,
                kind=kind,  # type: ignore[arg-type]
                ref=ref,
                label=label[:120],
                case_id=case_id,
            )
        return self.items[key].n

    def numbers(self) -> set[int]:
        return {s.n for s in self.items.values()}

    def reset(self) -> None:
        self.items.clear()


def guard_markers(text: str, allowed: set[int]) -> str:
    """Drop citation numbers no tool returned; an emptied marker disappears."""

    def keep(m: re.Match[str]) -> str:
        nums = [n.strip() for n in m.group(1).split(",") if int(n) in allowed]
        return f"[{', '.join(nums)}]" if nums else ""

    return re.sub(r"[ \t]{2,}", " ", MARKER.sub(keep, text)).strip()


def compact_citations(text: str, sources: list[OpsSource]) -> tuple[str, list[OpsSource]]:
    """Keep only cited sources, renumbered in citation order; groups become adjacent [n][m]."""
    by_n = {s.n: s for s in sources}
    order: list[int] = []

    def renumber(m: re.Match[str]) -> str:
        out = []
        for raw in m.group(1).split(","):
            n = int(raw)
            if n not in by_n:
                continue
            if n not in order:
                order.append(n)
            out.append(f"[{order.index(n) + 1}]")
        return "".join(out)

    text = MARKER.sub(renumber, text)
    return text, [by_n[n].model_copy(update={"n": i + 1}) for i, n in enumerate(order)]


def cited(text: str) -> set[int]:
    return {int(n) for m in MARKER.findall(text) for n in re.split(r"\s*,\s*", m)}


def _json(result: str) -> dict[str, Any]:
    try:
        data = json.loads(result)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def derive(name: str, args: dict[str, Any], result: str, write: bool = False) -> list[UiAction]:
    data = _json(result)
    if data.get("error"):
        return []
    if write:
        cid = args.get("case_id")
        if not cid:
            return []
        out = [UiAction(type="focus_case", case_id=cid)]
        if name in _WRITE_TARGET:
            out.append(UiAction(type="highlight", case_id=cid, target=_WRITE_TARGET[name]))  # type: ignore[arg-type]
        return out
    if name == "list_cases":
        filters = {k: args[k] for k in FILTER_KEYS if args.get(k) not in (None, "")}
        out = [UiAction(type="filter_radar", **filters)]
        rows = data.get("cases") or []
        out += [
            UiAction(type="highlight", case_id=r["case_id"], target="card")
            for r in rows[:HIGHLIGHT_CARDS]
        ]
        return out
    if name == "get_unit_history":
        cid = data.get("case_id")
        return [
            UiAction(type="highlight", case_id=cid, target="evidence", ref=ref)
            for ref in data.get("shown_refs") or []
        ]
    if name == "get_case" and data.get("case_id"):
        cid = data["case_id"]
        out = [UiAction(type="open_case", case_id=cid)]
        step = next((s for s in data.get("steps") or [] if s.get("state") != "done"), None)
        if step:
            out.append(UiAction(type="highlight", case_id=cid, target="steps", ref=step.get("id")))
        for e in (data.get("evidence") or [])[:READ_EVIDENCE]:
            out.append(UiAction(type="highlight", case_id=cid, target="evidence", ref=e.get("ref")))
        if data.get("guest_line"):
            out.append(UiAction(type="highlight", case_id=cid, target="guest_line"))
        out.append(UiAction(type="highlight", case_id=cid, target="owner"))
        return out
    return []
