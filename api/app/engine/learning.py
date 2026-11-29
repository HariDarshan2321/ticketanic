"""Learning loop wiring: knowledge-conflict hits draft KB fixes; hand-closed cases draft cards."""

import asyncio
import logging
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.agent import learn
from app.agent.kb_clickhouse import ClickHouseCardStore, ClickHouseKBStore
from app.agent.kb_store import CardStore, KBStore
from app.contracts import Case, Fact, KBFix
from app.engine.learning_cases import suggest_from_solved_cases
from app.engine.store import Store
from app.extract.gemini import GeminiClient
from app.rules.runner import Hit
from app.settings import get_settings


def kb_store_for(store: Store) -> KBStore:
    """Fixture mode keeps the shared in-memory store; real mode reads the engine's database."""
    return learn.get_kb_store() if get_settings().use_fixtures else ClickHouseKBStore(store)


def card_store_for(store: Store) -> CardStore:
    return learn.get_card_store() if get_settings().use_fixtures else ClickHouseCardStore(store)


log = logging.getLogger(__name__)
KB_RULES = frozenset({"R2", "R3", "R4"})
# The KB entry itself and guest words can never back a KB change.
NOT_EVIDENCE = learn.GUEST_CLAIM_SOURCES | {"knowledge.json"}


def _own_client() -> GeminiClient:
    # _sync runs on a throwaway event loop; the shared client's pool would stay bound to it.
    shared = learn.get_gemini()
    return GeminiClient() if isinstance(shared, GeminiClient) else shared


def _sync[T](coro: Coroutine[Any, Any, T]) -> T:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _facts(store: Store, refs: list[tuple[str, str]], entities: set[str]) -> list[Fact]:
    if not refs:
        return []
    rows = store.query(
        "SELECT * FROM facts WHERE (source_file, source_id) IN {refs:Array(Tuple(String, String))} "
        "AND entity_id IN {ids:Array(String)} ORDER BY ts, seq",
        {"refs": refs, "ids": sorted(entities)},
    )
    return [Fact(**{k: v for k, v in r.items() if k in Fact.model_fields}) for r in rows]


def stale_hits(store: Store, hits: list[Hit], kb: KBStore) -> list[learn.StaleHit]:
    out = []
    for hit in (h for h in hits if h.rule in KB_RULES):
        entities = set(hit.scope_ids) | (
            {hit.data["unit_id"]} if hit.data.get("unit_id") else set()
        )
        evidence = [e for e in hit.evidence if e.source_file not in NOT_EVIDENCE]
        facts = _facts(store, [(e.source_file, e.source_id) for e in evidence], entities)
        if not facts:
            continue
        for entry_id in kb.entry_ids():
            current = learn.latest_kb(kb, entry_id)
            if current and entities & set(current.links):
                reason = hit.data.get("title") or f"{hit.rule} contradicts this entry"
                out.append(
                    learn.StaleHit(
                        entry_id=entry_id,
                        rule=hit.rule,
                        reason=reason,
                        facts=facts,
                        evidence=evidence,
                    )
                )
    return out


def _seen(kb: KBStore, stale: learn.StaleHit) -> bool:
    refs = {f"{f.source_file}:{f.source_id}" for f in stale.facts}
    return any(set(r.evidence) == refs for r in kb.revisions(stale.entry_id))


def draft_kb_fixes(
    store: Store, hits: list[Hit], kb: KBStore, gemini: GeminiClient | None = None
) -> list[KBFix]:
    """One draft per (entry, evidence); a pending or decided draft for the same evidence wins."""
    gemini = gemini or _own_client()
    fixes = []
    for stale in stale_hits(store, hits, kb):
        if _seen(kb, stale):
            continue
        try:
            fixes.append(_sync(learn.draft_kb_fix(stale, kb, gemini=gemini)))
        except Exception:
            log.exception("kb fix draft failed for %s", stale.entry_id)  # never block the engine
    try:
        fixes += _sync(suggest_from_solved_cases(store, kb, gemini=gemini))
    except Exception:
        log.exception("kb add suggestions failed")
    return fixes


def draft_card_for(case: Case, cards: CardStore, gemini: GeminiClient | None = None) -> None:
    if case.status == "open" or case.card_id is not None:
        return
    if any(case.case_id in r.card.source for r in cards.card_records()):
        return
    try:
        _sync(learn.draft_card(case, cards, gemini=gemini or _own_client()))
    except Exception:
        log.exception("card draft failed for %s", case.case_id)
