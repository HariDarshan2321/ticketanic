from app import fixtures
from app.agent import learn
from app.engine import learning
from app.extract.gemini import GeminiClient, get_gemini


class _NoCards:
    def card_records(self):
        return []


def test_card_draft_never_uses_the_shared_gemini_client(monkeypatch):
    seen = []

    async def fake_draft(case, cards, gemini=None):
        seen.append(gemini)

    monkeypatch.setattr(learn, "draft_card", fake_draft)
    case = fixtures.case("c-3b9f04e1d2a7").model_copy(update={"status": "closed", "card_id": None})
    learning.draft_card_for(case, _NoCards())
    # A throwaway event loop must not bind the shared client's connection pool.
    assert len(seen) == 1 and isinstance(seen[0], GeminiClient) and seen[0] is not get_gemini()
