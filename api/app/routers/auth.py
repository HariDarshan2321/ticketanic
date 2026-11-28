from fastapi import APIRouter, HTTPException, Response, status

from app.contracts import LoginRequest, LoginResponse, SessionUser, VerifyRequest, VerifyResponse
from app.routers._stub import require_fixtures

router = APIRouter(prefix="/auth", tags=["agent"])

FIXTURE_CODE = "123456"
SESSION_COOKIE = "ticketanic_session"


@router.post("/login", response_model=LoginResponse)
def login(body: LoginRequest):
    # TODO(A5): check the password hash, start a Vonage Verify v2 SMS request.
    require_fixtures("A5")
    return LoginResponse(request_id="fixture-request")


@router.post("/verify", response_model=VerifyResponse)
def verify(body: VerifyRequest, response: Response):
    # TODO(A5): check the code with Vonage Verify v2, issue a signed session cookie.
    require_fixtures("A5")
    if body.code != FIXTURE_CODE:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "wrong code")
    response.set_cookie(SESSION_COOKIE, "fixture", httponly=True, samesite="lax")
    return VerifyResponse(ok=True, user=SessionUser(name="Lena Hartmann", role="staff"))
