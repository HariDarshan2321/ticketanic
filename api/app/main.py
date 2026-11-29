"""FastAPI app: logging, routers, CORS, and the live WebSocket message schemas in OpenAPI."""

import json
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic.json_schema import models_json_schema

from app.contracts import (
    LiveClientMessage,
    LiveServerMessage,
    LiveTip,
    OpsLiveClientMessage,
    OpsLiveServerMessage,
)
from app.headers import SecurityHeaders
from app.limits import RequestLimits
from app.routers import (
    auth,
    cards,
    cases,
    channels,
    chat,
    creative,
    guest,
    health,
    input,
    kb,
    live,
    metrics,
    ops,
    radar,
    replay,
    sources,
    voice,
    webhooks,
)
from app.settings import get_settings


class JsonLogFormatter(logging.Formatter):
    """One JSON object per line; Cloud Logging reads `severity` and `message`."""

    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "severity": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False)


class _DropQuery(logging.Filter):
    """Access logs keep the path only; webhook URLs carry a token in the query."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(logging.INFO)
    # Request URLs can carry tickets; httpx logs every outbound URL at INFO.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").addFilter(_DropQuery())


configure_logging()
VERSION = health.VERSION


def _warm_engine() -> None:
    try:
        from app.engine.clock import get_clock

        get_clock().refresh()
    except Exception as exc:  # warm-up is best effort; the first request retries
        logging.getLogger(__name__).warning("engine warm-up failed: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Real mode: run the rules once at boot so cases exist before the first staff request.
    if not get_settings().use_fixtures:
        threading.Thread(target=_warm_engine, name="engine-warmup", daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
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
app.add_middleware(RequestLimits)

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
        metrics,
        ops,
        webhooks,
        channels,
        creative,
        health,
    )
)
for router in ROUTERS:
    app.include_router(router)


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
