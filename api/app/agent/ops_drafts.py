"""Draft playbook cards, read-only: Tic can say a draft exists for a case's topic."""

import logging
import re
from functools import cache
from pathlib import Path
from typing import Any

import yaml

log = logging.getLogger("ticketanic.ops")

DRAFTS_DIR = Path(__file__).resolve().parents[2] / "playbooks" / "drafts"
MIN_STEM = 4
GENERIC = {"reported", "request", "issue", "case", "guest", "before", "arrival", "not"}


@cache
def _load(directory: str) -> tuple[dict[str, Any], ...]:
    out: list[dict[str, Any]] = []
    for path in sorted(Path(directory).glob("*.y*ml")):
        try:
            data = yaml.safe_load(path.read_text())
        except (OSError, yaml.YAMLError):
            log.warning("ops drafts: could not read %s", path.name)
            continue
        if isinstance(data, dict) and data.get("id"):
            out.append(data)
    return tuple(out)


def drafts() -> list[dict[str, Any]]:
    return list(_load(str(DRAFTS_DIR)))


def _topic_stems(draft: dict[str, Any]) -> set[str]:
    words = re.findall(r"[a-z]+", str(draft["id"]).lower())
    return {
        w[: max(MIN_STEM, len(w) - 2)] for w in words if len(w) >= MIN_STEM and w not in GENERIC
    }


def draft_for(text: str) -> dict[str, Any] | None:
    """First draft card whose id words (stemmed) appear in the case text."""
    haystack = text.lower()
    for draft in drafts():
        if any(re.search(rf"\b{stem}", haystack) for stem in _topic_stems(draft)):
            return draft
    return None


def draft_by_id(draft_id: str) -> dict[str, Any] | None:
    return next((d for d in drafts() if d["id"] == draft_id), None)
