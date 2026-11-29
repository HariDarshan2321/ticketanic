"use client";

import { useEffect, useRef, useState } from "react";

import { liveSocketUrl, type LiveServerMessage } from "@/lib/api";

type Status = "idle" | "mic" | "connecting" | "live" | "reconnecting" | "ended" | "error";
type Turn = { from: "guest" | "agent"; text: string };

const MAX_RETRIES = 3;
const BARGE_IN_WORDS = 3;
const REFUSED_CLOSE_CODES = [1008, 1013];

const STATUS_LABEL: Record<Status, string> = {
  idle: "",
  mic: "Allow microphone",
  connecting: "Connecting…",
  live: "On call",
  reconnecting: "Reconnecting…",
  ended: "Call ended",
  error: "Call ended",
};

function micErrorText(err: unknown): string {
  if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
    return "Voice needs a secure (https) page. Please write to us instead.";
  }
  const name = err instanceof DOMException ? err.name : "";
  if (name === "NotAllowedError" || name === "SecurityError") return "Allow the microphone in your browser settings, then call again.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No microphone found. Plug one in or write to us instead.";
  if (name === "NotReadableError") return "Your microphone is busy in another app. Close it and call again.";
  return "Voice could not start in this browser. Please write to us instead.";
}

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
  const playing = useRef(new Set<AudioBufferSourceNode>());
  const playAt = useRef(0);
  const replyOpen = useRef(false);
  const generation = useRef(0);
  const retries = useRef(0);
  const handedOver = useRef(false);

  useEffect(() => () => hangUp(), []);

  function play(b64: string, rate: number) {
    const ctx = (out.current ??= new AudioContext());
    if (ctx.state === "suspended") void ctx.resume();
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const pcm = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2));
    const buf = ctx.createBuffer(1, pcm.length, rate);
    buf.getChannelData(0).set(Float32Array.from(pcm, (s) => s / 32768));
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(ctx.destination);
    playing.current.add(src);
    src.onended = () => playing.current.delete(src);
    playAt.current = Math.max(playAt.current, ctx.currentTime);
    src.start(playAt.current);
    playAt.current += buf.duration;
  }

  function stopPlayback() {
    playing.current.forEach((s) => {
      try {
        s.stop();
      } catch {
        // already ended
      }
    });
    playing.current.clear();
    playAt.current = 0;
  }

  function onMessage(m: LiveServerMessage) {
    switch (m.type) {
      case "transcript_partial":
        setPartial(m.text ?? "");
        // The server cancels its reply after the same word count; drop audio already queued here.
        if ((m.text ?? "").trim().split(/\s+/).length >= BARGE_IN_WORDS) stopPlayback();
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
      case "call_end":
        endAfterPlayback(m.callback_by);
        break;
      case "handover":
        handedOver.current = true;
        setMode("assist");
        setHandover(m.text ?? "A colleague joins the call now.");
        break;
      case "error":
        setError(m.text ?? "Something went wrong.");
        break;
    }
  }

  async function startMic(ctx: AudioContext, media: MediaStream, id: number) {
    await ctx.audioWorklet.addModule("/pcm16-worklet.js");
    if (generation.current !== id) return;
    const node = new AudioWorkletNode(ctx, "pcm16");
    node.port.onmessage = (e) => {
      const socket = ws.current;
      if (socket?.readyState === WebSocket.OPEN) socket.send(e.data);
    };
    ctx.createMediaStreamSource(media).connect(node);
  }

  function endAfterPlayback(callbackBy?: string | null) {
    const id = generation.current;
    if (handedOver.current) {
      setHandover(callbackBy ? `A colleague will contact you by ${callbackBy}.` : "A colleague will contact you as soon as possible.");
    }
    const queued = out.current ? Math.max(0, playAt.current - out.current.currentTime) : 0;
    setTimeout(() => {
      if (generation.current !== id) return;
      generation.current += 1;
      release();
      setStatus("ended");
    }, queued * 1000 + 500);
  }

  function openSocket(id: number) {
    const socket = new WebSocket(liveSocketUrl(reservationId, undefined, { mode: "auto", lang: "en", token: guestToken }));
    ws.current = socket;
    socket.onopen = () => {
      if (generation.current !== id) return socket.close();
      retries.current = 0;
      setStatus("live");
    };
    socket.onmessage = (e) => ws.current === socket && onMessage(JSON.parse(e.data));
    socket.onclose = (e) => {
      if (ws.current !== socket) return;
      ws.current = null;
      if (REFUSED_CLOSE_CODES.includes(e.code)) return finish(e.code === 1013 ? "Too many calls just now. Try again in a few minutes." : "This call link is not valid.");
      if (retries.current >= MAX_RETRIES) return finish("The connection was lost. Please call again.");
      retries.current += 1;
      setStatus("reconnecting");
      setTimeout(() => generation.current === id && openSocket(id), 1000 * 2 ** (retries.current - 1));
    };
  }

  async function call() {
    if (generation.current > 0 && (ws.current || stream.current || mic.current)) return; // a double click must not open a second session
    const id = ++generation.current;
    retries.current = 0;
    replyOpen.current = false;
    handedOver.current = false;
    setError(null);
    setHandover(null);
    setTurns([]);
    setStatus("mic");
    // Created inside the click so Safari/iOS lets them run; resumed again after the permission prompt.
    const speaker = (out.current ??= new AudioContext());
    const listener = (mic.current = new AudioContext());
    void speaker.resume();
    void listener.resume();
    try {
      if (!navigator.mediaDevices?.getUserMedia) throw new Error("no mediaDevices");
      const media = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      if (generation.current !== id) return media.getTracks().forEach((t) => t.stop());
      stream.current = media;
      void listener.resume();
      setStatus("connecting");
      await startMic(listener, media, id);
      if (generation.current === id) openSocket(id);
    } catch (err) {
      if (generation.current !== id) return;
      finish(micErrorText(err), true);
    }
  }

  function release() {
    ws.current?.close();
    ws.current = null;
    stopPlayback();
    stream.current?.getTracks().forEach((t) => t.stop());
    stream.current = null;
    void mic.current?.close();
    mic.current = null;
    void out.current?.close();
    out.current = null;
  }

  function finish(message: string, failed = false) {
    generation.current += 1;
    release();
    setError(message);
    setStatus(failed ? "error" : "ended");
  }

  function hangUp() {
    generation.current += 1;
    release();
    setStatus((s) => (s === "idle" ? s : "ended"));
  }

  const active = status === "mic" || status === "connecting" || status === "live" || status === "reconnecting";

  return (
    <div className="space-y-3">
      {active ? (
        <button onClick={hangUp} className="btn h-14 w-full rounded-full bg-urgent text-base text-white">
          End call
        </button>
      ) : (
        <button onClick={call} className="btn btn-primary h-14 w-full rounded-full text-base">
          {status === "ended" || status === "error" ? "Call again" : "Call us"}
        </button>
      )}
      {(active || turns.length > 0 || error) && (
        <div className="card space-y-2" aria-live="polite">
          <div className="flex items-center gap-2 font-mono text-xs uppercase">
            <span
              aria-hidden
              className={`size-2 rounded-full ${status === "live" ? "animate-pulse bg-ok" : "bg-muted"}`}
            />
            <span>{STATUS_LABEL[status]}</span>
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
