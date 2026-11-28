import json
import re
from typing import Any

import pytest

from app import fixtures
from app.loader.pack import Pack
from tests.engine.clickhouse import pack

__all__ = ["pack"]

KEY_FACT = re.compile(r"\*\*(.+?)\*\*|\b\w*\d\w*\b|\b\w+!\w+\b")
CLAIM_WORDS = ("sticker", "minute", "second", "password", "passwort")


def _record(node: Any, source_id: str) -> dict[str, Any] | None:
    if isinstance(node, dict):
        if any(str(v) == source_id for v in node.values()):
            return node
        children = node.values()
    elif isinstance(node, list):
        children = node
    else:
        return None
    return next((r for c in children if (r := _record(c, source_id)) is not None), None)


def _evidence_text(pack: Pack, refs: list[str]) -> str:
    parts = []
    for ref in refs:
        file, source_id = ref.split(":", 1)
        data = json.loads((pack.data_dir / file).read_text())
        record = _record(data, source_id)
        assert record is not None, f"{ref} not in the data pack"
        parts.append(json.dumps(record, ensure_ascii=False))
    return " ".join(parts).lower()


def _digits(text: str) -> set[str]:
    return set(re.findall(r"\d+", text))


@pytest.mark.parametrize("fix", fixtures.kb_fixes(), ids=lambda f: f.entry_id)
def test_fixture_kb_fix_facts_are_in_cited_evidence(pack: Pack, fix) -> None:
    evidence = _evidence_text(pack, fix.proposed.evidence)
    body = fix.proposed.body
    for match in KEY_FACT.finditer(body):
        fact = match.group(1) or match.group(0)
        assert fact.lower() in evidence or _digits(fact) <= _digits(evidence), fact
    for sentence in re.split(r"[.\n]", body.lower()):
        for word in CLAIM_WORDS:
            assert word not in sentence or word in evidence, sentence
