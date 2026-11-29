"""Reject requests with many params or headers before FastAPI parses them (GHSA-f56c-v883-vx8r)."""

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

MAX_QUERY_PARAMS = 50
MAX_HEADERS = 100
MAX_FORM_BYTES = 256 * 1024
# Guest problem reports upload one photo of up to 5 MB.
MAX_MULTIPART_BYTES = 6 * 1024 * 1024
FORM_TYPES = (b"application/x-www-form-urlencoded", b"multipart/form-data")


class RequestLimits:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rejection = self._check(scope)
        if rejection is not None:
            await rejection(scope, receive, send)
            return
        await self.app(scope, receive, send)

    @staticmethod
    def _check(scope: Scope) -> PlainTextResponse | None:
        headers = scope["headers"]
        if len(headers) > MAX_HEADERS:
            return PlainTextResponse("Too many headers", status_code=431)
        query = scope.get("query_string", b"")
        if query and query.count(b"&") + 1 > MAX_QUERY_PARAMS:
            return PlainTextResponse("Too many query parameters", status_code=413)
        h = {k.lower(): v for k, v in headers}
        ctype = h.get(b"content-type", b"").lower()
        is_form = ctype.startswith(FORM_TYPES)
        cap = MAX_MULTIPART_BYTES if ctype.startswith(b"multipart/form-data") else MAX_FORM_BYTES
        length = h.get(b"content-length", b"")
        if is_form and (not length.isdigit() or int(length) > cap):
            return PlainTextResponse("Form body too large", status_code=413)
        return None
