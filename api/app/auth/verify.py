"""Vonage Verify v2 SMS codes, with a mock that accepts MOCK_CODE when keys are missing."""

import hmac
import logging
import uuid

from vonage_http_client.errors import HttpRequestError
from vonage_verify import SmsChannel, VerifyRequest

from app.auth.staff import NotConfiguredError, staff_settings
from app.integrations import vonage
from app.settings import get_settings

log = logging.getLogger(__name__)

MOCK_CODE = "123456"


def mocked() -> bool:
    return not vonage.credentials_present()


def fixture_mode() -> bool:
    """MOCK_CODE is accepted only with USE_FIXTURES=true and no Vonage credentials."""
    return get_settings().use_fixtures and mocked()


def start(phone: str | None = None) -> str:
    """Send a code by SMS and return the Verify request_id."""
    if mocked():
        if not fixture_mode():
            raise NotConfiguredError("Vonage Verify is not configured")
        return f"mock-{uuid.uuid4()}"
    to = vonage.normalise_number(phone or staff_settings().staff_phone)
    if not to:
        raise NotConfiguredError("STAFF_PHONE is not set")
    request = VerifyRequest(brand=staff_settings().verify_brand, workflow=[SmsChannel(to=to)])
    response = vonage.client().verify.start_verification(request)
    log.info("verify started for %s", vonage.mask_number(to))
    return response.request_id


def check(request_id: str, code: str) -> bool:
    if mocked():
        return fixture_mode() and hmac.compare_digest(code, MOCK_CODE)
    try:
        vonage.client().verify.check_code(request_id=request_id, code=code)
    except HttpRequestError as err:
        # Wrong, expired and too-many-attempts all arrive as 4xx errors.
        log.info("verify check refused: %s", type(err).__name__)
        return False
    return True
