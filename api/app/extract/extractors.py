"""A3 extraction tasks: one prompt + schema each. Record keys are `<task>/<source_id>`."""

from datetime import date

from app.extract.gemini import GeminiClient, get_gemini
from app.extract.schemas import (
    Availability,
    EmailFacts,
    FieldReply,
    JobNoteFacts,
    MessageClaims,
)

SYSTEM = (
    "You extract structured data for a short-term rental operator in Germany. "
    "Use only what the text says; never guess values. Times are Europe/Berlin. "
    "Use snake_case English attribute names (heating, hot_water, router, wifi_ssid, "
    "door_code, battery). Write summaries in short English."
)


async def email_facts(
    subject: str, body: str, received_at: str, *, source_id: str, gemini: GeminiClient | None = None
) -> EmailFacts:
    prompt = (
        "Extract every operational fact from this email: which building (or part, e.g. "
        "front building = Vorderhaus), what changes, the new value, from when and until when. "
        "Set until_is_estimate when the end time is approximate ('ca.', 'about').\n"
        f"Received: {received_at}\nSubject: {subject}\n\n{body}"
    )
    return await (gemini or get_gemini()).generate(
        prompt, EmailFacts, key=f"email_facts/{source_id}", system=SYSTEM, cached=True
    )


async def message_claims(
    text: str, sender: str, sent_at: str, *, source_id: str, gemini: GeminiClient | None = None
) -> MessageClaims:
    prompt = (
        "This is one chat message. List what the sender claims about the stay or the flat "
        "(claims), any promise made by anyone with its due time if given (promises; a guest "
        "reporting that staff promised something is a staff promise), and whether the message "
        "is only thanks with nothing left to do (is_thanks).\n"
        f"Sender: {sender}\nSent: {sent_at}\n\n{text}"
    )
    return await (gemini or get_gemini()).generate(
        prompt, MessageClaims, key=f"message_claims/{source_id}", system=SYSTEM
    )


async def job_note_facts(
    job_name: str,
    notes: str,
    unit_id: str | None,
    *,
    source_id: str,
    gemini: GeminiClient | None = None,
) -> JobNoteFacts:
    prompt = (
        "This is a finished cleaning or repair job. List what changed in the flat "
        "(attribute and new value, e.g. router model, wifi_ssid), the fault code if any, "
        "and the follow-up if any.\n"
        f"Unit: {unit_id}\nJob: {job_name}\nNotes: {notes}"
    )
    return await (gemini or get_gemini()).generate(
        prompt, JobNoteFacts, key=f"job_note_facts/{source_id}", system=SYSTEM, cached=True
    )


async def field_reply(
    text: str, task: str, *, source_id: str, gemini: GeminiClient | None = None
) -> FieldReply:
    prompt = (
        "A field worker replied to a task on WhatsApp (text or voice-note transcript). "
        "Did they accept it, is it done, which facts did they report (attribute, new value), "
        "and which new issues did they mention?\n"
        f"Task: {task}\nReply: {text}"
    )
    return await (gemini or get_gemini()).generate(
        prompt, FieldReply, key=f"field_reply/{source_id}", system=SYSTEM
    )


async def availability(
    person: str,
    text: str,
    city: str | None,
    today: date,
    *,
    source_id: str,
    gemini: GeminiClient | None = None,
) -> Availability:
    prompt = (
        "Turn this staff availability note into on-call windows (start inclusive, end "
        "exclusive, whole days run 00:00 to 00:00 next day) and regular weekdays. "
        f"Today is {today:%A %Y-%m-%d}; dates without a year are the next such date.\n"
        f"Person: {person}\nCity: {city}\nNote: {text}"
    )
    return await (gemini or get_gemini()).generate(
        prompt, Availability, key=f"availability/{source_id}", system=SYSTEM, cached=True
    )
