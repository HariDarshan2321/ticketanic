"""Staff login: password, then Vonage Verify code, then a signed session cookie."""

from fastapi import APIRouter, Depends, HTTPException, Response, status

from app.auth import session
from app.auth import verify as two_factor
from app.auth.ratelimit import RateLimit
from app.auth.staff import NotConfiguredError, check_password, staff_user
from app.contracts import LoginRequest, LoginResponse, VerifyRequest, VerifyResponse
from app.settings import Settings, get_settings

router = APIRouter(prefix="/auth", tags=["agent"])

login_limit = RateLimit(max_calls=10, per_seconds=60)
verify_limit = RateLimit(max_calls=10, per_seconds=60)
DEFAULT_SESSION_SECRET = Settings.model_fields["session_secret"].default.get_secret_value()


def _not_configured(err: Exception) -> HTTPException:
    return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(err))


@router.post("/login", response_model=LoginResponse, dependencies=[Depends(login_limit)])
def login(body: LoginRequest):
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
    if not two_factor.check(body.request_id, body.code):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong code")
    user = staff_user()
    session.set_cookie(response, user)
    return VerifyResponse(ok=True, user=user)
