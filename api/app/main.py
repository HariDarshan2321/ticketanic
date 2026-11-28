from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.contracts import Health
from app.routers import (
    auth,
    cards,
    cases,
    chat,
    input,
    kb,
    live,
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
    allow_origins=[get_settings().web_origin],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ROUTERS = tuple(
    m.router
    for m in (radar, cases, sources, input, replay, auth, kb, cards, chat, voice, live, webhooks)
)
for router in ROUTERS:
    app.include_router(router)


@app.get("/health", response_model=Health, tags=["meta"])
def health():
    return Health(status="ok", use_fixtures=get_settings().use_fixtures, version=VERSION)
