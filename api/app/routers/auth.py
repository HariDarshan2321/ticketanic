"""Staff login: password, then Vonage Verify code, then a signed session cookie."""

import hmac

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import RedirectResponse

from app.auth import session
from app.auth import verify as two_factor
from app.auth.ratelimit import RateLimit
from app.auth.session import Staff
from app.auth.staff import NotConfiguredError, check_password, staff_settings, staff_user
from app.contracts import (
    LiveTicket,
    LoginRequest,
    LoginResponse,
    LogoutResponse,
    SessionUser,
    VerifyRequest,
    VerifyResponse,
)
from app.settings import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["agent"])

login_limit = RateLimit(max_calls=10, per_seconds=60)
verify_limit = RateLimit(max_calls=10, per_seconds=60)
# Behind the web proxy every caller shares one IP, so also limit per user and per request.
login_user_limit = RateLimit(max_calls=10, per_seconds=300)
verify_request_limit = RateLimit(max_calls=5, per_seconds=300)
DEFAULT_SESSION_SECRET = Settings.model_fields["session_secret"].default.get_secret_value()


def _not_configured(err: Exception) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(err))


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(login_limit)])
def login(body: LoginRequest):
    login_user_limit.hit(body.username.strip().lower())
    try:
        if not check_password(body.username, body.password):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong username or password")
        return LoginResponse(request_id=two_factor.start())
    except NotConfiguredError as err:
        raise _not_configured(err) from err


@router.post("/verify", response_model=VerifyResponse, dependencies=[Depends(verify_limit)])
def verify(body: VerifyRequest, response: Response):
    s = get_settings()
    if not s.use_fixtures and s.session_secret.get_secret_value() == DEFAULT_SESSION_SECRET:
        raise _not_configured(NotConfiguredError("SESSION_SECRET is not set"))
    verify_request_limit.hit(body.request_id)
    if not two_factor.check(body.request_id, body.code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong code")
    user = staff_user()
    session.set_cookie(response, user)
    return VerifyResponse(ok=True, user=user)


@router.get(
    "/demo",
    response_class=RedirectResponse,
    status_code=status.HTTP_303_SEE_OTHER,
    dependencies=[Depends(login_limit)],
)
def demo_login(t: str = "") -> RedirectResponse:
    """Jury link: a long shared token logs in without password or SMS code."""
    expected = staff_settings().demo_login_token.get_secret_value()
    if not expected or not hmac.compare_digest(t.encode(), expected.encode()):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    response = RedirectResponse("/radar", status_code=status.HTTP_303_SEE_OTHER)
    session.set_cookie(response, SessionUser(name="Jury (demo)", role="staff"))
    return response


@router.get(
    "/jury",
    response_class=RedirectResponse,
    status_code=status.HTTP_303_SEE_OTHER,
    dependencies=[Depends(login_limit)],
)
def jury_login() -> RedirectResponse:
    """The login page's Jury button: no password or SMS while JURY_LOGIN_OPEN is true."""
    if not staff_settings().jury_login_open:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    response = RedirectResponse("/radar", status_code=status.HTTP_303_SEE_OTHER)
    session.set_cookie(response, SessionUser(name="Jury (demo)", role="staff"))
    return response


@router.get("/me", response_model=SessionUser)
def me(user: Staff):
    return user


@router.post("/logout", response_model=LogoutResponse)
def logout(response: Response):
    session.clear_cookie(response)
    return LogoutResponse(ok=True)


@router.post("/live-ticket", response_model=LiveTicket)
def live_ticket(user: Staff):
    """Short-lived ticket for the staff /live WebSocket, which runs on the API origin."""
    return LiveTicket(ticket=session.live_ticket(user), expires_in=session.TICKET_TTL_S)
