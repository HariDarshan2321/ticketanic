"""Deterministic topic of a guest message (EN/DE/IT/FR/ES keywords); cards match on it."""

import re

# Order is priority: the first topic with a keyword hit wins.
TOPICS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (name, re.compile(rx, re.IGNORECASE))
    for name, rx in (
        (
            "pests",
            r"bed ?bugs?|\bbugs\b|\bbites?\b|wanzen|\bbisse\b|ungeziefer|kakerlak|cockroach|"
            r"\bmice\b|\brats?\b|cimici|punture|punaises|piq[uû]res|chinches|picaduras",
        ),
        ("mould", r"mou?ld|schimmel|muffa|moisissure|\bmoho\b"),
        (
            "noise",
            r"\bnoise|\bnoisy|\bloud\b|police|polizei|l[äa]rm|ruhest[öo]rung|rumore|\bbruit|ruido",
        ),
        ("smoke", r"\bsmoke|rauchmelder|\brauch\b|\bfumo\b|fum[ée]e|\bhumo\b"),
        (
            "dirty",
            r"\bdirty|not clean|unclean|filthy|schmutzig|dreckig|nicht sauber|\bsporco|"
            r"pas propre|\bsucio",
        ),
        (
            "pets",
            r"\bdogs?\b|\bpets?\b|\bhund|haustier|\bcane\b|\bchien|\bperro|\bcats?\b|\bkatze",
        ),
        (
            "late_checkout",
            r"late check[- ]?out|check[- ]?out.{0,20}later|sp[äa]ter auschecken|"
            r"bis \d{1,2}(:\d\d)? ?uhr (noch )?bleiben|stay until \d|uscire pi[uù] tardi|"
            r"salida tard[ií]a",
        ),
        (
            "extension",
            r"\bextend|\bextension|one more (week|night)|stay longer|verl[äa]nger|"
            r"noch eine (woche|nacht)|prolung|prolong",
        ),
    )
)


def classify_topic(text: str) -> str:
    return next((name for name, rx in TOPICS if rx.search(text)), "")


def topic_of_messages(texts: list[str]) -> str:
    """Newest message first; the first message with a topic decides."""
    return next((t for text in texts if (t := classify_topic(text))), "")
