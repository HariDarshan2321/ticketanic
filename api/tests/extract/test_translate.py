import pytest

from app.extract import translate
from app.extract.translate import Translation, looks_english, translate_to_english


@pytest.fixture(autouse=True)
def _fresh_cache():
    translate_to_english.cache_clear()
    yield
    translate_to_english.cache_clear()


@pytest.mark.parametrize(
    ("text", "english"),
    [
        ("The heating is not working in my flat", True),
        ("ok thanks", True),
        ("Die Heizung ist nicht warm und wir frieren", False),
        ("El wifi no funciona, ¿puede ayudarnos?", False),
        ("Ninaomba msaada, maji hayatoki", False),
    ],
)
def test_english_detection(text, english):
    assert looks_english(text) is english


def test_english_passes_through_without_gemini(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("Gemini must not be called")

    monkeypatch.setattr(translate, "GeminiClient", boom)
    assert translate_to_english("The key box is empty and we are outside", "m1") is None


def test_unavailable_gemini_gives_no_translation():
    assert translate_to_english("Die Heizung ist kaputt und wir frieren", "no-record") is None


def test_recorded_translation_is_used_when_not_live(monkeypatch):
    rec = {"language": "German", "english": "The heating is broken."}
    monkeypatch.setattr(translate, "load_recorded", lambda key: rec)
    got = translate_to_english("Die Heizung ist kaputt und wir frieren", "m2")
    assert got == Translation(language="German", english="The heating is broken.")
