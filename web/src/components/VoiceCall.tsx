"use client";

import { useEffect, useRef, useState } from "react";

import { liveSocketUrl, type LiveServerMessage } from "@/lib/api";

type Status = "idle" | "connecting" | "live" | "ended" | "error";
type Turn = { from: "guest" | "agent"; text: string };

// 16 kHz mono PCM16 in 80 ms frames (1280 samples), the format Gradium STT expects.
const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor() { super(); this.buf = []; }
  process(inputs) {
    const ch = inputs[0][0];
    if (ch) for (const s of ch) this.buf.push(Math.max(-1, Math.min(1, s)) * 0x7fff);
    while (this.buf.length >= 1280) this.port.postMessage(Int16Array.from(this.buf.splice(0, 1280)).buffer);
    return true;
  }
}
registerProcessor("pcm16", Pcm16);`;

export function VoiceCall({ reservationId, guestToken }: { reservationId: string; guestToken: string }) {
  const [status, setStatus] = useState<Status>("idle");
  const [mode, setMode] = useState<"auto" | "assist">("auto");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [partial, setPartial] = useState("");
  const [handover, setHandover] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const ws = useRef<WebSocket | null>(null);
  const mic = useRef<AudioContext | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const out = useRef<AudioContext | null>(null);
  const playAt = useRef(0);
  const replyOpen = useRef(false);

  useEffect(() => () => hangUp(), []);

  function play(b64: string, rate: number) {
    const ctx = (out.current ??= new AudioContext());
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pcm = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2));
    const buf = ctx.createBuffer(1, pcm.length, rate);
    buf.getChannelData(0).set(Float32Array.from(pcm, (s) => s / 32768));
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    playAt.current = Math.max(playAt.current, ctx.currentTime);
    src.start(playAt.current);
    playAt.current += buf.duration;
  }

  function onMessage(m: LiveServerMessage) {
    switch (m.type) {
      case "transcript_partial":
        setPartial(m.text ?? "");
        break;
      case "transcript":
        setPartial("");
        replyOpen.current = false;
        if (m.text) setTurns((t) => [...t, { from: "guest", text: m.text! }]);
        break;
      case "agent_text": {
        const text = m.text;
        if (!text) break;
        const merge = replyOpen.current;
        replyOpen.current = true;
        setTurns((t) =>
          merge && t.at(-1)?.from === "agent"
            ? [...t.slice(0, -1), { from: "agent", text: `${t.at(-1)!.text} ${text}` }]
            : [...t, { from: "agent", text }],
        );
        break;
      }
      case "agent_reply":
        // Repeats the agent_text sentences already shown; it only closes the reply bubble.
        replyOpen.current = false;
        break;
      case "agent_audio":
        if (m.audio) play(m.audio, m.sample_rate ?? 24000);
        break;
      case "mode":
        if (m.mode) setMode(m.mode);
        break;
      case "handover":
        setMode("assist");
        setHandover(m.text ?? "A colleague joins the call now.");
        break;
      case "error":
        setError(m.text ?? "Something went wrong.");
        break;
    }
  }

  async function startMic(socket: WebSocket) {
    const ctx = new AudioContext({ sampleRate: 16000 });
    mic.current = ctx;
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], { type: "text/javascript" })));
    const media = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    stream.current = media;
    const node = new AudioWorkletNode(ctx, "pcm16");
    node.port.onmessage = (e) => ws.current === socket && socket.readyState === WebSocket.OPEN && socket.send(e.data);
    ctx.createMediaStreamSource(media).connect(node);
  }

  async function call() {
    if (ws.current) return; // one socket per call: a double click must not open a second session
    setStatus("connecting");
    replyOpen.current = false;
    out.current ??= new AudioContext();
    setError(null);
    setHandover(null);
    setTurns([]);
    try {
      const socket = new WebSocket(liveSocketUrl(reservationId, undefined, { mode: "auto", lang: "en", token: guestToken }));
      ws.current = socket;
      socket.onmessage = (e) => ws.current === socket && onMessage(JSON.parse(e.data));
      socket.onclose = () => {
        if (ws.current !== socket) return;
        ws.current = null;
        setStatus((s) => (s === "error" ? s : "ended"));
      };
      socket.onerror = () => {
        if (ws.current !== socket) return;
        setError("The call could not connect.");
        setStatus("error");
      };
      socket.onopen = async () => {
        if (ws.current !== socket) return socket.close();
        try {
          setStatus("live");
          await startMic(socket);
        } catch {
          setError("Allow the microphone to talk to us.");
          setStatus("error");
          socket.close();
        }
      };
    } catch (e) {
      setError(e instanceof Error ? e.message : "The call could not connect.");
      setStatus("error");
    }
  }

  function hangUp() {
    ws.current?.close();
    ws.current = null;
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    void mic.current?.close();
    mic.current = null;
    void out.current?.close();
    out.current = null;
    playAt.current = 0;
    setStatus((s) => (s === "idle" ? s : "ended"));
  }

  const active = status === "connecting" || status === "live";

  return (
    <div className="space-y-3">
      {active ? (
        <button onClick={hangUp} className="btn h-14 w-full rounded-full bg-urgent text-base text-white">
          Hang up
        </button>
      ) : (
        <button onClick={call} className="btn btn-primary h-14 w-full rounded-full text-base">
          {status === "ended" ? "Call again" : "Call us"}
        </button>
      )}
      {(active || turns.length > 0 || error) && (
        <div className="card space-y-2" aria-live="polite">
          <div className="flex items-center gap-2 font-mono text-xs uppercase">
            <span
              aria-hidden
              className={`size-2 rounded-full ${status === "live" ? "animate-pulse bg-ok" : "bg-muted"}`}
            />
            <span>{status === "connecting" ? "Connecting…" : status === "live" ? "On call" : "Call ended"}</span>
            <span className={`ml-auto rounded-full px-2 py-0.5 ${mode === "auto" ? "bg-brand text-brand-ink" : "bg-medium-soft text-medium"}`}>
              {mode === "auto" ? "Auto" : "Assist"}
            </span>
          </div>
          {turns.map((t, i) => (
            <p key={i} className={`max-w-[85%] rounded-2xl px-3 py-2 ${t.from === "guest" ? "ml-auto bg-ink text-ink-inverse" : "bg-bg"}`}>
              {t.text}
            </p>
          ))}
          {partial && <p className="ml-auto max-w-[85%] rounded-2xl px-3 py-2 text-muted italic">{partial}</p>}
          {status === "live" && turns.length === 0 && !partial && <p className="text-sm text-muted">Speak now. We listen.</p>}
          {handover && <p className="rounded-xl bg-medium-soft p-3 text-sm text-medium">{handover}</p>}
          {error && <p className="text-sm text-urgent">{error}</p>}
        </div>
      )}
    </div>
  );
}
