"""Facts from emails (input to R3): once an email is visible, extract its facts (A3) and pin them
to the building (or property) it names. Extraction is cached per email."""

import json
import logging
import re
import unicodedata
from datetime import datetime
from typing import Any

from app.contracts import Fact
from app.engine.store import Store

log = logging.getLogger(__name__)

SOURCE_FILE = "emails.json"
_FRONT = re.compile(r"(?i)\b(vorderhaus|front)\b|\bVH\b")
_BACK = re.compile(r"(?i)\b(hinterhaus|back)\b|\bHH\b")


def _norm(text: str) -> str:
    text = text.replace("ß", "ss")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"str(asse|\.)", "str", text)


def _layers(store: Store, t: datetime) -> dict[str, dict[str, str]]:
    rows = store.query(
        "SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value FROM facts "
        "WHERE entity_type IN ('property', 'building') AND ts <= {t:DateTime64(3)} "
        "AND attribute IN ('name', 'parent', 'notes', 'address') GROUP BY entity_id, attribute",
        {"t": t},
    )
    out: dict[str, dict[str, str]] = {}
    for r in rows:
        out.setdefault(r["entity_id"], {})[r["attribute"]] = r["value"]
    return out


def resolve_building(store: Store, ref: str, t: datetime) -> str | None:
    """Building (or property) an email names, by street + house number, then front/back."""
    layers = _layers(store, t)
    ref_n = _norm(ref)
    props = [
        pid
        for pid, f in layers.items()
        if pid.startswith("prp-") and f.get("address") and _norm(f["address"]) in ref_n
    ]
    if not props:
        return None
    prop = props[0]
    buildings = [b for b, f in layers.items() if b.startswith("bld-") and f.get("parent") == prop]
    if len(buildings) == 1:
        return buildings[0]
    for pattern in (_FRONT, _BACK):
        if pattern.search(ref):
            match = [b for b in buildings if pattern.search(layers[b].get("notes", ""))]
            if len(match) == 1:
                return match[0]
    return prop


def _extract(email: dict[str, Any]) -> list[Any]:
    from app.engine.extraction import run_extractor
    from app.extract.extractors import email_facts

    result, _live = run_extractor(
        email_facts,
        str(email.get("subject") or ""),
        str(email.get("body") or ""),
        str(email.get("received_at") or ""),
        source_id=str(email["source_id"]),
    )
    return list(result.facts)


def ingest_emails(store: Store, t: datetime, seen: set[str]) -> int:
    """Write facts for emails visible at t that were not processed yet; returns facts written."""
    rows = store.query(
        "SELECT source_id, ts, payload FROM events "
        "WHERE kind = 'email' AND ts <= {t:DateTime64(3)} ORDER BY ts, seq",
        {"t": t},
    )
    done = {
        r["source_id"]
        for r in store.query(
            "SELECT DISTINCT source_id FROM facts WHERE source_file = {f:String}",
            {"f": SOURCE_FILE},
        )
    }
    written = 0
    for row in rows:
        sid = row["source_id"]
        if sid in seen or sid in done:
            continue
        seen.add(sid)
        payload = json.loads(row["payload"])
        email = {**payload, "source_id": sid, "received_at": row["ts"].isoformat()}
        try:
            facts = _extract(email)
        except Exception:
            log.warning("email_facts failed for %s", sid, exc_info=True)
            continue
        out: list[Fact] = []
        for f in facts:
            target = resolve_building(store, f.building_ref, t)
            if target is None:
                continue
            values = {
                f.attribute: f.new_value,
                f"{f.attribute}_from": f.valid_from.isoformat() if f.valid_from else None,
                f"{f.attribute}_until": f.valid_until.isoformat() if f.valid_until else None,
                f"{f.attribute}_summary": f.summary,
            }
            for attribute, value in values.items():
                if value:
                    out.append(
                        Fact(
                            entity_type="building" if target.startswith("bld-") else "property",
                            entity_id=target,
                            attribute=attribute,
                            value=value,
                            ts=row["ts"],
                            seq=store.next_seq(),
                            source_file=SOURCE_FILE,
                            source_id=sid,
                            confidence=0.7 if f.until_is_estimate else 0.9,
                        )
                    )
        store.insert_facts(out)
        written += len(out)
    return written
