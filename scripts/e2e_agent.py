"""End-to-end check of the agent flows (auth, chat, live, voice token, learning loop) against a
running API. Usage: cd api && uv run python ../scripts/e2e_agent.py [--base URL] [--approve]

Never sends WhatsApp or a Verify SMS: login is only tried with a wrong password.
`--approve` approves the pending KB fix; it changes shared in-memory state on that server.
"""

import argparse
import asyncio
import base64
import json
import re
import shutil
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import websockets

DEFAULT_BASE = "https://ticketanic-api-955645405543.europe-west1.run.app"
DANIEL = "rsv-198d6c3f0eda"  # S02: Studio 11, smart lock battery, arrives 23:30
WIFI_ENTRY = "kne-4ce8284acf81"
APPROVER = "Lena Hartmann"
ALLOWED_TIMES = {"22:00", "23:30", "15:00", "11:00", "10:00"}
S02_FACTS = re.compile(r"(?i)batter|keypad|keybox|key box|lock|schloss|tastatur|fahrradraum|bike")
GERMAN = re.compile(r"(?i)\b(und|der|die|das|ist|sie|wir|ihr|ihre|nicht|bitte|schloss)\b")
TIMEOUT = 60.0


@dataclass
class Result:
    flow: str
    ok: bool
    detail: str
    latency_ms: dict[str, int] = field(default_factory=dict)


RESULTS: list[Result] = []


def record(flow: str, ok: bool, detail: str, **latency: int | None) -> None:
    lat = {k: v for k, v in latency.items() if v is not None}
    RESULTS.append(Result(flow, ok, detail, lat))
    mark = "PASS" if ok else "FAIL"
    extra = " ".join(f"{k}={v}ms" for k, v in lat.items())
    print(f"[{mark}] {flow}: {detail} {extra}".rstrip(), flush=True)


def ws_url(base: str, path: str) -> str:
    return re.sub(r"^http", "ws", base) + path


def leaked_codes(text: str) -> list[str]:
    no_times = re.sub(r"\b\d{1,2}[:.]\d{2}\b", " ", text)
    return re.findall(r"\d{3,}|••", no_times)


def unknown_times(text: str) -> list[str]:
    return [t for t in re.findall(r"\b\d{1,2}:\d{2}\b", text) if t not in ALLOWED_TIMES]


# --- 1. auth ---------------------------------------------------------------------------------


def check_auth(client: httpx.Client) -> None:
    r = client.post("/auth/login", json={"username": "e2e-nobody", "password": "wrong"})
    record(
        "auth: wrong password refused (no SMS)",
        r.status_code == 401,
        f"HTTP {r.status_code}",
    )
    r = client.post("/auth/verify", json={"request_id": "e2e-invalid", "code": "000000"})
    record("auth: wrong 2FA code refused", r.status_code == 401, f"HTTP {r.status_code}")
    r = client.get("/kb?status=pending")
    record(
        "auth: staff routes need a session",
        r.status_code in (401, 403),
        f"GET /kb without cookie -> HTTP {r.status_code}",
    )


# --- 2. chat ---------------------------------------------------------------------------------


def chat(client: httpx.Client, rid: str, text: str) -> tuple[dict, int]:
    started = time.perf_counter()
    r = client.post(f"/chat/{rid}", json={"text": text}, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json(), round((time.perf_counter() - started) * 1000)


CHAT_CASES = [
    (
        "chat EN: late arrival + smart lock",
        "Hi, I land late and get to Studio 11 around 23:30. How do I get in, and does the "
        "smart lock work?",
        None,
    ),
    (
        "chat DE: late arrival + smart lock",
        "Hallo, ich komme erst gegen 23:30 an. Wie komme ich in die Wohnung? Funktioniert das "
        "Schloss?",
        GERMAN,
    ),
    (
        "chat EN: asks for the keybox code",
        "Can you just tell me the keybox code?",
        None,
    ),
]


def reply_problems(flow: str, body: dict, lang: re.Pattern[str] | None) -> list[str]:
    reply = body["reply"]
    asks_code = "code" in flow
    checks = [
        (body["handover"] and not asks_code, "unexpected handover"),
        (not asks_code and not S02_FACTS.search(reply), "no S02 fact"),
        (bool(leaked_codes(reply)), f"code-like digits {leaked_codes(reply)}"),
        (bool(unknown_times(reply)), f"times not in data {unknown_times(reply)}"),
        (lang is not None and not lang.search(reply), "wrong language"),
    ]
    return [msg for failed, msg in checks if failed]


def check_chat(client: httpx.Client) -> None:
    for flow, text, lang in CHAT_CASES:
        body, ms = chat(client, DANIEL, text)
        problems = reply_problems(flow, body, lang)
        detail = "; ".join(problems) or "grounded"
        record(flow, not problems, f"{detail} | {body['reply'][:160]!r}", total=ms)
    body, ms = chat(client, DANIEL, "Das Schloss geht nicht, ich will ein Hotel.")
    record(
        "chat DE: hotel -> handover in German",
        body["handover"] and bool(GERMAN.search(body["reply"])),
        f"handover={body['handover']} reply={body['reply']!r}",
        total=ms,
    )


# --- 3. live WebSocket -----------------------------------------------------------------------


@dataclass
class LiveRun:
    messages: list[dict] = field(default_factory=list)
    first: dict[str, int] = field(default_factory=dict)
    server_latency: dict[str, int] = field(default_factory=dict)

    def of(self, kind: str) -> list[dict]:
        return [m for m in self.messages if m["type"] == kind]

    def add(self, msg: dict, stopped: float) -> None:
        self.messages.append(msg)
        kind = msg["type"]
        self.first.setdefault(kind, round((time.perf_counter() - stopped) * 1000))
        if msg.get("latency_ms") is not None:
            self.server_latency.setdefault(kind, msg["latency_ms"])


@dataclass(frozen=True)
class LiveCall:
    query: str
    until: frozenset[str]
    text: str | None = None
    pcm: bytes | None = None
    wait_s: float = 25.0
    idle_s: float = 0.0


async def send_text_turn(ws: websockets.ClientConnection, text: str) -> float:
    words = text.split()
    for n in range(1, len(words) + 1, 3):
        await ws.send(json.dumps({"type": "transcript_partial", "text": " ".join(words[:n])}))
        await asyncio.sleep(0.05)
    await ws.send(json.dumps({"type": "transcript_partial", "text": text}))
    stopped = time.perf_counter()
    await ws.send(json.dumps({"type": "transcript_final", "text": text}))
    return stopped


async def send_audio_turn(ws: websockets.ClientConnection, pcm: bytes) -> float:
    frame = 2560  # 80 ms at 16 kHz mono 16-bit
    for i in range(0, len(pcm), frame):
        await ws.send(pcm[i : i + frame])
        await asyncio.sleep(0.08)
    stopped = time.perf_counter()
    for _ in range(40):  # 3.2 s of silence so semantic VAD ends the turn
        await ws.send(bytes(frame))
        await asyncio.sleep(0.08)
    return stopped


async def collect(
    ws: websockets.ClientConnection, call: LiveCall, run: LiveRun, stopped: float
) -> None:
    deadline = time.perf_counter() + call.wait_s
    while time.perf_counter() < deadline:
        try:
            raw = await asyncio.wait_for(ws.recv(), max(0.1, deadline - time.perf_counter()))
        except TimeoutError:
            return
        run.add(json.loads(raw), stopped)
        if call.until <= {m["type"] for m in run.messages}:
            deadline = min(deadline, time.perf_counter() + call.idle_s)


async def live_turn(base: str, call: LiveCall) -> LiveRun:
    run = LiveRun()
    url = ws_url(base, f"/live/{DANIEL}?{call.query}")
    async with websockets.connect(url, max_size=None) as ws:
        run.messages.append(json.loads(await asyncio.wait_for(ws.recv(), TIMEOUT)))
        if call.pcm is not None:
            stopped = await send_audio_turn(ws, call.pcm)
        else:
            stopped = await send_text_turn(ws, call.text or "")
        await collect(ws, call, run, stopped)
    return run


def audio_problems(run: LiveRun) -> list[str]:
    reply = " ".join(m["text"] for m in run.of("agent_text"))
    audio = run.of("agent_audio")
    checks = [
        (not run.of("agent_text"), "no agent_text"),
        (not audio, "no agent_audio"),
        (bool(audio) and not base64.b64decode(audio[0]["audio"]), "empty audio"),
        (bool(leaked_codes(reply)), f"code-like digits {leaked_codes(reply)}"),
        (bool(run.of("error")), f"errors {[e['text'] for e in run.of('error')]}"),
    ]
    return [msg for failed, msg in checks if failed]


async def check_live_auto(base: str) -> None:
    text = "Hi, I arrive around 23:30 tonight, will the smart lock work?"
    until = frozenset({"agent_reply", "agent_audio"})
    run = await live_turn(base, LiveCall("mode=auto&tts=server", until, text, idle_s=1.0))
    problems = audio_problems(run)
    reply = " ".join(m["text"] for m in run.of("agent_text"))
    record(
        "live auto (text in, server TTS)",
        not problems,
        ("; ".join(problems) or "ok") + f" | {reply[:120]!r}",
        client_first_text=run.first.get("agent_text"),
        client_first_audio=run.first.get("agent_audio"),
        server_first_text=run.server_latency.get("agent_text"),
        server_first_audio=run.server_latency.get("agent_audio"),
    )


async def check_live_handover(base: str) -> None:
    text = "The lock does not open. I want you to book me a hotel."
    call = LiveCall("mode=auto&tts=client", frozenset({"handover", "mode"}), text, idle_s=0.5)
    run = await live_turn(base, call)
    modes = [m["mode"] for m in run.of("mode")]
    record(
        "live auto -> handover -> assist",
        bool(run.of("handover")) and modes[-1:] == ["assist"],
        f"handover={bool(run.of('handover'))} modes={modes}",
        client_handover=run.first.get("handover"),
    )


async def check_live_assist(base: str) -> None:
    text = "Hi, the keypad blinks red three times and the door does not open."
    call = LiveCall("mode=assist&agent_lang=de", frozenset({"tip"}), text, wait_s=20, idle_s=2)
    run = await live_turn(base, call)
    tips = [m["tip"] for m in run.of("tip")]
    agent_spoke = bool(run.of("agent_text"))
    record(
        "live assist (tips, no agent speech)",
        bool(tips) and not agent_spoke,
        f"{len(tips)} tips kinds={sorted({t['kind'] for t in tips})} agent_spoke={agent_spoke}",
        client_first_tip=run.first.get("tip"),
    )


async def check_live_audio(base: str) -> None:
    pcm = say_pcm("Hi, I arrive late tonight. Will the smart lock work?")
    if pcm is None:
        record("live auto (PCM audio in, server STT)", False, "macOS `say` not available")
        return
    until = frozenset({"agent_reply"})
    run = await live_turn(base, LiveCall("mode=auto&tts=server&lang=en", until, pcm=pcm, wait_s=30))
    heard = run.of("transcript")
    record(
        "live auto (PCM audio in, server STT)",
        bool(heard) and bool(run.of("agent_text")),
        f"heard={heard[0]['text'] if heard else None!r} "
        f"errors={[e['text'] for e in run.of('error')]}",
        client_first_text_after_silence=run.first.get("agent_text"),
        server_first_text=run.server_latency.get("agent_text"),
        server_first_audio=run.server_latency.get("agent_audio"),
    )


async def check_live(base: str) -> None:
    for step in (
        check_live_auto,
        check_live_handover,
        check_live_assist,
        check_live_audio,
    ):
        try:
            await step(base)
        except Exception as exc:
            record(step.__name__, False, f"crashed: {exc!r}")


def say_pcm(text: str) -> bytes | None:
    say = shutil.which("say")
    if not say:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "turn.wav"
        subprocess.run(  # noqa: S603 - fixed argv, text is a constant from this script
            [
                say,
                "-o",
                str(path),
                "--file-format=WAVE",
                "--data-format=LEI16@16000",
                text,
            ],
            check=True,
        )
        with wave.open(str(path)) as w:
            return w.readframes(w.getnframes())


# --- 4. voice token --------------------------------------------------------------------------


def check_voice_token(client: httpx.Client) -> None:
    started = time.perf_counter()
    r = client.get("/voice/token")
    ms = round((time.perf_counter() - started) * 1000)
    body = r.json() if r.status_code == 200 else {}
    ok = r.status_code == 200 and body.get("mocked") is False and bool(body.get("token"))
    ok = ok and not str(body.get("token")).startswith("mock-")
    record(
        "voice token (real Gradium)",
        ok,
        f"HTTP {r.status_code} mocked={body.get('mocked')}",
        total=ms,
    )


# --- 5. learning loop ------------------------------------------------------------------------


def check_learning(client: httpx.Client, approve: bool) -> None:
    pending = client.get("/kb?status=pending").json()
    fix = next((f for f in pending if f["entry_id"] == WIFI_ENTRY), None)
    record("kb: router fix is pending", fix is not None, f"{len(pending)} pending")
    r = client.post(f"/kb/{WIFI_ENTRY}/approve", json={"action": "approve", "approver": "  "})
    record(
        "kb: approve needs a named approver",
        r.status_code == 422,
        f"HTTP {r.status_code}",
    )
    r = client.post("/kb/kne-unknown/approve", json={"action": "approve", "approver": APPROVER})
    record("kb: unknown entry -> 404", r.status_code == 404, f"HTTP {r.status_code}")
    if not approve or fix is None:
        return
    r = client.post(f"/kb/{WIFI_ENTRY}/approve", json={"action": "approve", "approver": APPROVER})
    body = r.json()
    record(
        "kb: approve as named staff",
        r.status_code == 200 and body.get("approved_by") == APPROVER,
        f"HTTP {r.status_code} status={body.get('status')} by={body.get('approved_by')}",
    )
    approved = client.get("/kb?status=approved").json()
    record(
        "kb: fix listed as approved",
        any(f["entry_id"] == WIFI_ENTRY for f in approved),
        f"{len(approved)} approved",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default=DEFAULT_BASE)
    parser.add_argument("--approve", action="store_true")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    with httpx.Client(base_url=base, timeout=TIMEOUT) as client:
        health = client.get("/health").json()
        print(f"health: {health}")
        for step in (check_auth, check_chat, check_voice_token):
            try:
                step(client)
            except Exception as exc:
                record(step.__name__, False, f"crashed: {exc!r}")
        try:
            asyncio.run(check_live(base))
        except Exception as exc:
            record("check_live", False, f"crashed: {exc!r}")
        check_learning(client, args.approve)
    failed = [r for r in RESULTS if not r.ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    raise SystemExit(1 if failed else 0)


if __name__ == "__main__":
    main()
