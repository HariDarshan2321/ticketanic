"""WhatsApp task text in the field person's language; English when theirs is not covered."""

import json

DEFAULT_LANGUAGE = "en"

_TEMPLATES = {
    "en": {
        "task": "Task",
        "also": "Also",
        "due": "Due",
        "reply": "Reply 1 = I do it, 2 = I can't. Send a voice note when done.",
    },
    "de": {
        "task": "Aufgabe",
        "also": "Außerdem",
        "due": "Fällig",
        "reply": "Antwort 1 = mache ich, 2 = geht nicht. Danach bitte eine Sprachnachricht.",
    },
    "sw": {
        "task": "Kazi",
        "also": "Pia",
        "due": "Muda",
        "reply": "Jibu 1 = Nitafanya, 2 = Siwezi. Tuma ujumbe wa sauti ukimaliza.",
    },
}


def pick_language(languages: str | None) -> str:
    """First language in the person's list (JSON array) that we have a template for."""
    try:
        listed = json.loads(languages) if languages else []
    except ValueError:
        listed = []
    if not isinstance(listed, list):
        return DEFAULT_LANGUAGE
    return next((x for x in listed if x in _TEMPLATES), DEFAULT_LANGUAGE)


def render(language: str, title: str, task: str, others: list[str], due: str | None) -> str:
    t = _TEMPLATES.get(language, _TEMPLATES[DEFAULT_LANGUAGE])
    lines = [title, f"{t['task']}: {task}", *(f"{t['also']}: {x}" for x in others)]
    if due:
        lines.append(f"{t['due']}: {due}")
    lines.append(t["reply"])
    return "\n".join(lines)
