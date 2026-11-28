"""FastAPI app: routers, CORS, /health, and the live WebSocket message schemas in OpenAPI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic.json_schema import models_json_schema

from app.contracts import (
    Health,
    LiveClientMessage,
    LiveServerMessage,
    LiveTip,
    OpsLiveClientMessage,
    OpsLiveServerMessage,
)
from app.headers import SecurityHeaders
from app.routers import (
    auth,
    cards,
    cases,
    chat,
    guest,
    input,
    kb,
    live,
    ops,
    radar,
    replay,
    sources,
    voice,
    webhooks,
)
from app.settings import get_settings

VERSION = "0.1.0"

app = FastAPI(
    title="Ticketanic API",
    version=VERSION,
    description="Spots guest problems before the guest does, owns them, sends them, closes them.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().web_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Guest-Token"],
)
app.add_middleware(SecurityHeaders)

ROUTERS = tuple(
    m.router
    for m in (
        radar,
        cases,
        sources,
        input,
        replay,
        auth,
        kb,
        cards,
        chat,
        guest,
        voice,
        live,
        ops,
        webhooks,
    )
)
for router in ROUTERS:
    app.include_router(router)


@app.get("/health", response_model=Health, tags=["meta"])
def health():
    return Health(status="ok", use_fixtures=get_settings().use_fixtures, version=VERSION)


_base_openapi = app.openapi


def _openapi_with_live_messages() -> dict:
    # WebSocket messages are not routes; publish their schemas so the web types include them.
    if app.openapi_schema is None:
        schema = _base_openapi()
        models = [
            (m, "validation")
            for m in (
                LiveClientMessage,
                LiveServerMessage,
                LiveTip,
                OpsLiveClientMessage,
                OpsLiveServerMessage,
            )
        ]
        _, defs = models_json_schema(models, ref_template="#/components/schemas/{model}")
        schema["components"]["schemas"].update(defs["$defs"])
    return app.openapi_schema


app.openapi = _openapi_with_live_messages
