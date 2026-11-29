"""Resolve-or-handover policy (ADR 0010): signals, fixed lines and the question cap, all in code."""

import re
from datetime import datetime

from app.contracts.common import BERLIN

_PHRASES = {
    "anger": (
        r"unacceptable|ridiculous|outrageous|furious|angry|disgrace|scandal\w*|fed up|sick of|"
        r"useless|terrible|worst|disgusting|unverschämt\w*|inakzeptabel|lächerlich|wütend|sauer|"
        r"frechheit|skandal\w*|katastroph\w*|inacceptable|scandaleu\w*|furieu\w*|honteu\w*|"
        r"inaceptable|vergonzos\w*|indignante|absurd\w*|inaceit\w*|vergonha|inaccettabile|"
        r"vergogna|assurd\w*|arrabbiat\w*"
    ),
    "human": (
        r"human|real person|manager|supervisor|someone else|speak to (a |an )?(person|someone)|"
        r"mensch\w*|vorgesetzt\w*|chef\w*|leitung|humain|responsable|directeur|directrice|"
        r"persona real|gerente|humano|pessoa|persona reale|operatore|responsabile"
    ),
    "safety": (
        r"danger\w*|unsafe|fire|gas (leak|smell)|gasgeruch|emergency|ambulance|police|"
        r"electric shock|gefahr|gefährlich\w*|feuer|brand|notfall|krankenwagen|polizei|stromschlag|"
        r"danger|dangereu\w*|urgence|incendie|peligro\w*|peligros\w*|emergencia|incêndio|"
        r"perigo\w*|emergência|pericolo\w*|pericolos\w*|emergenza|incendio"
    ),
    "health": (
        r"sick|ill|fever|injured|hurt|pregnant|asthma|doctor|hospital|krank\w*|fieber|verletzt|"
        r"schwanger|arzt|ärztin|krankenhaus|malade|fièvre|blessé\w*|enceinte|médecin|hôpital|"
        r"enferm\w*|fiebre|herid\w*|embarazada|médico|hospital|doente|febre|ferid\w*|grávida|"
        r"malat\w*|febbre|ferit\w*|incinta|medico|ospedale"
    ),
}
_VULNERABLE = (
    r"baby|babies|newborn|infant|elderly|disabled|wheelchair|säugling|baby|neugeboren\w*|"
    r"rollstuhl|behindert\w*|bébé|nourrisson|âgé\w*|fauteuil roulant|bebé|anciano\w*|"
    r"silla de ruedas|recém-nascido|idos[oa]|cadeira de rodas|bambino|neonato|anzian\w*|"
    r"sedia a rotelle"
)
_PROBLEM = (
    r"cold|freez\w*|heat\w*|hot water|no water|broken|not working|locked|leak\w*|kalt|"
    r"heizung|warmwasser|kaputt|funktioniert nicht|froid|chauffage|frío|calefacción|frio|"
    r"aquecimento|freddo|riscaldamento"
)
_WORD = r"(?<![^\W\d_]){}(?![^\W\d_])"
_SIGNALS = {name: re.compile(_WORD.format(f"(?:{p})"), re.I) for name, p in _PHRASES.items()}
_VULNERABLE_RE = re.compile(_WORD.format(f"(?:{_VULNERABLE})"), re.I)
_PROBLEM_RE = re.compile(_WORD.format(f"(?:{_PROBLEM})"), re.I)

_GOODBYE = re.compile(
    r"(?i)\b(thanks?|thank you|bye|goodbye|that'?s all|cheers|danke|vielen dank|tschüss|"
    r"auf wiedersehen|merci|au revoir|gracias|adiós|adios|obrigad[oa]|tchau|grazie|"
    r"arrivederci|ciao)\b"
)
_GOODBYE_MAX_WORDS = 7

_FILLER_QUESTION = re.compile(
    r"(?i)(anything else|any other (question|problem|issue)|can i help (you )?with|"
    r"how else can i|noch (etwas|eine frage)|sonst (noch )?(etwas|was)|autre chose|"
    r"algo más|algo mas|mais alguma|altro\b.*\?|qualcos'altro)"
)

_STOP = {"with", "from", "that", "this", "have", "just", "still", "again", "there", "about"}


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}", text.lower()) if w not in _STOP}


def conflict_reason(text: str, earlier_guest: list[str], agent_replied: bool) -> str | None:
    """Why this guest turn needs a human at once, or None. No LLM involved."""
    for name, pattern in _SIGNALS.items():
        if pattern.search(text):
            return f"guest signal: {name}"
    if _VULNERABLE_RE.search(text) and _PROBLEM_RE.search(text):
        return "guest signal: vulnerable guest with a problem"
    if agent_replied and any(len(_stems(text) & _stems(t)) >= 2 for t in earlier_guest):
        return "same issue raised twice"
    return None


def is_goodbye(text: str, agent_replied: bool) -> bool:
    short = len(text.split()) <= _GOODBYE_MAX_WORDS and "?" not in text
    return agent_replied and short and bool(_GOODBYE.search(text))


def is_question(sentence: str) -> bool:
    return sentence.rstrip().endswith("?")


def is_filler_question(sentence: str) -> bool:
    return is_question(sentence) and bool(_FILLER_QUESTION.search(sentence))


def callback_time(due: datetime | None, now: datetime) -> str | None:
    """HH:MM from the case due time; None when it is unknown or already past."""
    if due is None or due <= now:
        return None
    return f"{due.astimezone(BERLIN):%H:%M}"


HANDOVER_LINE = {
    "en": "I understand, and I am sorry. I am passing this to {team} now.",
    "de": "Ich verstehe, und es tut mir leid. Ich gebe das jetzt an {team} weiter.",
    "fr": "Je comprends, et je suis désolé. Je transmets cela maintenant à {team}.",
    "es": "Lo entiendo y lo siento. Paso esto ahora a {team}.",
    "pt": "Compreendo e lamento. Estou a passar isto agora a {team}.",
    "it": "Capisco, e mi dispiace. Passo questo ora a {team}.",
}
CALLBACK_LINE = {
    "en": "A colleague will contact you by {time}.",
    "de": "Eine Kollegin oder ein Kollege meldet sich bis {time} bei Ihnen.",
    "fr": "Un collègue vous contactera avant {time}.",
    "es": "Un compañero se pondrá en contacto con usted antes de las {time}.",
    "pt": "Um colega entrará em contacto consigo até às {time}.",
    "it": "Un collega la contatterà entro le {time}.",
}
CALLBACK_ASAP_LINE = {
    "en": "A colleague will contact you as soon as possible.",
    "de": "Eine Kollegin oder ein Kollege meldet sich so schnell wie möglich bei Ihnen.",
    "fr": "Un collègue vous contactera dès que possible.",
    "es": "Un compañero se pondrá en contacto con usted lo antes posible.",
    "pt": "Um colega entrará em contacto consigo o mais depressa possível.",
    "it": "Un collega la contatterà il prima possibile.",
}
CLOSING_LINE = {
    "en": "Thank you for your patience. Goodbye.",
    "de": "Danke für Ihre Geduld. Auf Wiederhören.",
    "fr": "Merci de votre patience. Au revoir.",
    "es": "Gracias por su paciencia. Hasta luego.",
    "pt": "Obrigado pela sua paciência. Até breve.",
    "it": "Grazie per la pazienza. Arrivederci.",
}
GOODBYE_LINE = {
    "en": "You are welcome. Goodbye.",
    "de": "Gern geschehen. Auf Wiederhören.",
    "fr": "Avec plaisir. Au revoir.",
    "es": "De nada. Hasta luego.",
    "pt": "De nada. Até breve.",
    "it": "Prego. Arrivederci.",
}


def handover_lines(lang: str, team: str, time: str | None) -> list[str]:
    callback = CALLBACK_LINE[lang].format(time=time) if time else CALLBACK_ASAP_LINE[lang]
    return [HANDOVER_LINE[lang].format(team=team), callback, CLOSING_LINE[lang]]


def _template_regex(template: str) -> str:
    parts = re.split(r"\{(?:team|time)\}", template)
    return ".+?".join(re.escape(p) for p in parts)


_FIXED = re.compile(
    "|".join(
        _template_regex(t)
        for table in (
            HANDOVER_LINE,
            CALLBACK_LINE,
            CALLBACK_ASAP_LINE,
            CLOSING_LINE,
            GOODBYE_LINE,
        )
        for t in table.values()
    )
)


def is_fixed_line(sentence: str) -> bool:
    return bool(_FIXED.fullmatch(sentence))
