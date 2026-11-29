"""Request and response bodies for the endpoints in docs/TASKS.md section 1.5."""

from typing import Any, Literal

from pydantic import Field

from app.contracts.cases import Case, CaseSummary
from app.contracts.common import Contract, Ts
from app.contracts.events import Event
from app.contracts.live import Message


class Health(Contract):
    status: Literal["ok"]
    use_fixtures: bool
    version: str


class LoginRequest(Contract):
    username: str
    password: str


class LoginResponse(Contract):
    request_id: str


class VerifyRequest(Contract):
    request_id: str
    code: str = Field(pattern=r"^\d{4,8}$")


class SessionUser(Contract):
    name: str
    role: Literal["staff", "lead", "admin"]


class VerifyResponse(Contract):
    ok: bool
    user: SessionUser


class LogoutResponse(Contract):
    ok: bool


class LiveTicket(Contract):
    ticket: str = Field(description="Pass as `?ticket=` on the staff /live WebSocket.")
    expires_in: int = Field(description="Seconds until the ticket expires.")


class RadarResponse(Contract):
    t: Ts
    above: list[CaseSummary] = Field(description="A guest wrote.")
    below: list[CaseSummary] = Field(description="Predicted; no guest has written yet.")


class DispatchRequest(Contract):
    step_id: str | None = Field(default=None, description="Defaults to the current step.")
    to_person: str | None = Field(default=None, description="Defaults to the case owner.")


class DispatchResponse(Contract):
    case: Case
    message_id: str
    mocked: bool


class EscalateRequest(Contract):
    reason: str = "does not answer"


class CloseRequest(Contract):
    reason: str
    close_as: Literal["prevented", "closed"] = "closed"


class VerifyFixRequest(Contract):
    guest_informed: bool = Field(default=False, description="Staff told the guest the guest line.")


class SourceRecord(Contract):
    file: str
    id: str
    record: dict[str, Any]


class InputRequest(Contract):
    kind: Literal["guest_message", "device_value", "booking", "note"]
    reservation_id: str | None = None
    entity_id: str | None = None
    attribute: str | None = None
    value: str | None = None
    text: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class InputResponse(Contract):
    event: Event
    cases_changed: list[str]


class ReplayEvent(Contract):
    event_id: str
    at: Ts
    kind: str
    by: str
    text: str
    refs: dict[str, str]
    conditional: bool = Field(description="Starts with 'If': fires only on Fire or a case action.")
    fired: bool


class ReplayState(Contract):
    t: Ts
    start: Ts
    end: Ts
    playing: bool
    speed: float = Field(gt=0, description="Replay seconds per wall-clock second.")
    events: list[ReplayEvent]


class ReplayCommand(Contract):
    t: Ts | None = None
    play: bool | None = None
    fire: str | None = Field(default=None, description="event_id of a conditional event.")


class ApprovalRequest(Contract):
    action: Literal["approve", "edit", "reject"]
    approver: str
    edited_text: str | None = Field(default=None, description="New body (KB) or YAML (card).")
    note: str | None = None


class ChatRequest(Contract):
    text: str = Field(min_length=1, max_length=4000)


class ChatResponse(Contract):
    reply: str
    handover: bool
    case_id: str | None = None
    guardrail_flags: list[str] = Field(description="Guardrails that rewrote or blocked the draft.")
    messages: list[Message]


class VoiceToken(Contract):
    token: str
    expires_at: Ts
    stt_url: str
    tts_url: str
    mocked: bool = False


class WebhookAck(Contract):
    ok: bool


class ChannelInbound(Contract):
    """One guest message relayed from Airbnb, Booking or email (signed relay)."""

    channel: str = Field(pattern=r"^[a-z][a-z0-9_-]{1,30}$", description="airbnb, booking, email")
    external_thread_id: str = Field(min_length=1, max_length=200)
    reservation_id: str | None = Field(default=None, max_length=100)
    guest_name: str | None = Field(default=None, max_length=200)
    text: str = Field(min_length=1, max_length=2000)
    sent_at: Ts | None = None


class ChannelReply(Contract):
    reply_text: str = Field(description="Post this back on the platform thread.")
    handover: bool
    case_id: str | None = None


class GuestLink(Contract):
    token: str = Field(description="HMAC-signed reservation id + expiry; opaque to clients.")
    path: str = Field(description="Web path of the guest page: /g/<token>.")
    expires_at: Ts


class GuestStay(Contract):
    reservation_id: str = Field(description="Used by the existing chat and voice endpoints.")
    guest_name: str | None = None
    flat_name: str | None = None
    arrival_date: str | None = None
    departure_date: str | None = None
    check_in_time: str | None = None
    check_out_time: str | None = None
    language: str = "en"


class GuestReportResponse(Contract):
    case_id: str
    priority: Literal["urgent", "high", "medium", "low"]
    next_update_by: Ts | None = None
    line: str = Field(description="Confirmation sentence in the guest's language.")


class GuestCaseStatus(Contract):
    """What a guest may see of a case: no steps, owners, phones, notes or codes."""

    case_id: str
    state: Literal["received", "in_progress", "done"]
    next_update_by: Ts | None = None
    guest_line: str | None = None
