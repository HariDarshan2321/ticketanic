"""Guest link: signed `/g/{token}` stay view, problem report with photo, and case status."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status

from app.agent.context import AgentContext, ContextProvider, get_context_provider
from app.agent.guest import GuestAgent
from app.agent.photos import MAX_BYTES, PhotoError, clean, photo_store
from app.auth import guest_link
from app.auth.ratelimit import RateLimit
from app.auth.session import STAFF_ONLY
from app.contracts import Case, GuestCaseStatus, GuestLink, GuestReportResponse, GuestStay
from app.contracts.common import BERLIN
from app.engine.cases import fold

router = APIRouter(tags=["guest"])

read_limit = RateLimit(max_calls=60, per_seconds=60)
report_limit = RateLimit(max_calls=5, per_seconds=600)
LINK_GRACE = timedelta(days=2)
INVALID_LINK = "This link is not valid any more."

RECEIVED_LINE = {
    "en": "We have it. Next update by {time}. Ref {ref}",
    "de": "Wir kümmern uns. Nächste Rückmeldung bis {time}. Ref {ref}",
    "fr": "C'est noté. Prochaine mise à jour avant {time}. Réf {ref}",
    "es": "Lo tenemos. Próxima actualización antes de las {time}. Ref {ref}",
    "it": "Ricevuto. Prossimo aggiornamento entro le {time}. Rif {ref}",
    "pt": "Recebido. Próxima atualização até às {time}. Ref {ref}",
}
URGENT_LINE = {
    "en": "We have it. A colleague is on it now. Ref {ref}",
    "de": "Wir kümmern uns. Eine Kollegin ist jetzt dran. Ref {ref}",
    "fr": "C'est noté. Une collègue s'en occupe maintenant. Réf {ref}",
    "es": "Lo tenemos. Una compañera se ocupa ahora. Ref {ref}",
    "it": "Ricevuto. Una collega se ne occupa adesso. Rif {ref}",
    "pt": "Recebido. Uma colega trata disso agora. Ref {ref}",
}


async def _stay(
    token: str, provider: ContextProvider, limit: RateLimit
) -> tuple[guest_link.GuestClaim, AgentContext]:
    claim = guest_link.verify(token)
    if claim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID_LINK)
    limit.hit(f"guest:{claim.reservation_id}")
    ctx = await provider.load(claim.reservation_id)
    if ctx.unit_id is None and ctx.guest_name is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, INVALID_LINK)
    return claim, ctx


def _lang(requested: str | None, ctx: AgentContext) -> str:
    for lang in (requested, ctx.language):
        if lang and lang[:2].lower() in RECEIVED_LINE:
            return lang[:2].lower()
    return "en"


@router.post("/guest-links/{reservation_id}", response_model=GuestLink, dependencies=STAFF_ONLY)
async def mint_link(
    reservation_id: str,
    provider: Annotated[ContextProvider, Depends(get_context_provider)],
):
    ctx = await provider.load(reservation_id)
    if ctx.unit_id is None and ctx.guest_name is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"reservation {reservation_id} not found")
    now = datetime.now(UTC)
    expires = now + timedelta(days=guest_link.DEFAULT_TTL_S // 86400)
    if departure := ctx.unit_facts.get("reservation:departureDate"):
        stay_end = datetime.fromisoformat(departure).replace(tzinfo=BERLIN) + LINK_GRACE
        expires = max(stay_end, now + timedelta(days=1))
    claim = guest_link.mint(reservation_id, int((expires - now).total_seconds()))
    token = guest_link.sign(claim.reservation_id, claim.expires_at)
    return GuestLink(
        token=token,
        path=f"/g/{token}",
        expires_at=datetime.fromtimestamp(claim.expires_at, UTC),
    )


@router.get("/g/{token}", response_model=GuestStay)
async def guest_stay(
    token: str, provider: Annotated[ContextProvider, Depends(get_context_provider)]
):
    claim, ctx = await _stay(token, provider, read_limit)
    facts = ctx.unit_facts
    return GuestStay(
        reservation_id=claim.reservation_id,
        guest_name=ctx.guest_name,
        flat_name=facts.get("name"),
        arrival_date=facts.get("reservation:arrivalDate"),
        departure_date=facts.get("reservation:departureDate"),
        check_in_time=facts.get("reservation:checkInTime"),
        check_out_time=facts.get("reservation:checkOutTime"),
        language=ctx.language,
    )


@router.post("/g/{token}/report", response_model=GuestReportResponse)
async def guest_report(
    token: str,
    provider: Annotated[ContextProvider, Depends(get_context_provider)],
    text: Annotated[str, Form(min_length=1, max_length=2000)],
    danger: Annotated[bool, Form()] = False,
    language: Annotated[str | None, Form(max_length=16)] = None,
    photo: Annotated[UploadFile | None, File()] = None,
):
    claim, ctx = await _stay(token, provider, report_limit)
    photo_ids: tuple[str, ...] = ()
    if photo is not None and photo.filename:
        data = await photo.read(MAX_BYTES + 1)
        try:
            kind, cleaned = clean(data, photo.content_type)
        except PhotoError as exc:
            code = (
                status.HTTP_413_CONTENT_TOO_LARGE
                if len(data) > MAX_BYTES
                else status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
            )
            raise HTTPException(code, str(exc)) from exc
        photo_ids = (photo_store.put(kind, cleaned).photo_id,)
    agent = GuestAgent(claim.reservation_id, provider, channel="chat")
    reason = "guest reports danger" if danger else "guest report form"
    await agent.log_report(ctx, text)
    case_id = await agent.open_guest_case(ctx, text, reason, danger=danger, photo_ids=photo_ids)
    case = fold(await provider.case_history(case_id))
    if case is None:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "case not stored")
    lang = _lang(language, ctx)
    if case.priority == "urgent" or case.due_at is None:
        line = URGENT_LINE[lang].format(ref=case_id)
    else:
        line = RECEIVED_LINE[lang].format(
            time=f"{case.due_at.astimezone(BERLIN):%H:%M}", ref=case_id
        )
    return GuestReportResponse(
        case_id=case_id, priority=case.priority, next_update_by=case.due_at, line=line
    )


def _guest_view(case: Case) -> GuestCaseStatus:
    told = [e.data.get("text") for e in case.history if e.type == "guest_told"]
    if case.status != "open":
        state = "done"
    elif any(s.state != "todo" for s in case.steps):
        state = "in_progress"
    else:
        state = "received"
    return GuestCaseStatus(
        case_id=case.case_id,
        state=state,
        next_update_by=case.due_at if case.status == "open" else None,
        guest_line=next((t for t in reversed(told) if isinstance(t, str)), case.guest_line),
    )


@router.get("/g/{token}/cases/{case_id}", response_model=GuestCaseStatus)
async def guest_case(
    token: str,
    case_id: str,
    provider: Annotated[ContextProvider, Depends(get_context_provider)],
):
    claim, ctx = await _stay(token, provider, read_limit)
    case = fold(await provider.case_history(case_id)) or ctx.case(case_id)
    if case is None or claim.reservation_id not in case.scope_ids:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "case not found")
    return _guest_view(case)


@router.get(
    "/guest-photos/{photo_id}",
    response_class=Response,
    dependencies=STAFF_ONLY,
    responses={200: {"content": {m: {} for m in ("image/jpeg", "image/png", "image/webp")}}},
)
def guest_photo(photo_id: str):
    photo = photo_store.get(photo_id)
    if photo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "photo not found")
    return Response(
        photo.data,
        media_type=photo.content_type,
        headers={
            "Content-Disposition": "inline",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
