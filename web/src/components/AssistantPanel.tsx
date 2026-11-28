"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import {
  browserApi,
  type OpsLiveServerMessage,
  type OpsPending,
  type OpsToolCall,
  type OpsTurnResponse,
  opsSocketUrl,
} from "@/lib/api";

type Line = { from: "you" | "assistant"; text: string; calls?: OpsToolCall[]; caseIds?: string[] };

// 16 kHz mono PCM16 in 80 ms frames, same framing as the /live call.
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

export function AssistantPanel({ caseId }: { caseId?: string }) {
  const [open, setOpen] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [pending, setPending] = useState<OpsPending | null>(null);
  const [busy, setBusy] = useState(false);
  const [talking, setTalking] = useState(false);
  const [partial, setPartial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const convo = useRef<string | undefined>(undefined);
  const ws = useRef<WebSocket | null>(null);
  const mic = useRef<{ ctx: AudioContext; stream: MediaStream } | null>(null);
  const out = useRef<AudioContext | null>(null);
  const playAt = useRef(0);
  const input = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  useEffect(
    () => () => {
      ws.current?.close();
      stopMic();
    },
    [],
  );

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  function onTurn(turn: OpsTurnResponse) {
    convo.current = turn.conversation_id;
    setPending(turn.pending ?? null);
    setLines((l) => [
      ...l,
      { from: "assistant", text: turn.reply, calls: turn.tool_calls, caseIds: turn.case_ids },
    ]);
  }

  async function send(text: string, confirm?: boolean) {
    setBusy(true);
    setError(null);
    if (text) setLines((l) => [...l, { from: "you", text }]);
    const { data } = await browserApi.POST("/ops/assistant", {
      body: { text, confirm: confirm ?? null, conversation_id: convo.current ?? null, case_id: caseId ?? null },
    });
    setBusy(false);
    if (data) onTurn(data);
    else setError("The assistant did not answer. Try again.");
  }

  function submit(form: FormData) {
    const text = String(form.get("text") ?? "").trim();
    if (text) void send(text);
  }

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

  function onSocket(m: OpsLiveServerMessage) {
    if (m.type === "transcript_partial") setPartial(m.text ?? "");
    if (m.type === "transcript" && m.text) {
      setPartial("");
      setLines((l) => [...l, { from: "you", text: m.text! }]);
    }
    if (m.type === "turn" && m.turn) onTurn(m.turn);
    if (m.type === "audio" && m.audio) play(m.audio, m.sample_rate ?? 24000);
    if (m.type === "error" && m.text) setError(m.text);
  }

  async function socket(): Promise<WebSocket | null> {
    if (ws.current && ws.current.readyState === WebSocket.OPEN) return ws.current;
    const { data } = await browserApi.POST("/auth/live-ticket");
    if (!data) return null;
    const sock = new WebSocket(opsSocketUrl(data.ticket, convo.current));
    sock.binaryType = "arraybuffer";
    sock.onmessage = (e) => onSocket(JSON.parse(e.data) as OpsLiveServerMessage);
    sock.onclose = () => (ws.current = null);
    await new Promise<void>((resolve, reject) => {
      sock.onopen = () => resolve();
      sock.onerror = () => reject(new Error("socket"));
    });
    if (caseId) sock.send(JSON.stringify({ type: "text", text: "", case_id: caseId }));
    ws.current = sock;
    return sock;
  }

  async function startTalk() {
    if (talking) return;
    setError(null);
    try {
      const sock = await socket();
      if (!sock) return setError("Login expired. Reload the page.");
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1 } });
      const ctx = new AudioContext({ sampleRate: 16000 });
      const url = URL.createObjectURL(new Blob([WORKLET], { type: "application/javascript" }));
      await ctx.audioWorklet.addModule(url);
      const node = new AudioWorkletNode(ctx, "pcm16");
      node.port.onmessage = (e) => sock.readyState === WebSocket.OPEN && sock.send(e.data as ArrayBuffer);
      ctx.createMediaStreamSource(stream).connect(node);
      mic.current = { ctx, stream };
      setTalking(true);
    } catch {
      setError("Microphone or voice connection is not available. Type instead.");
    }
  }

  function stopMic() {
    mic.current?.stream.getTracks().forEach((t) => t.stop());
    void mic.current?.ctx.close();
    mic.current = null;
    setTalking(false);
  }

  function pttKey(e: React.KeyboardEvent, down: boolean) {
    if (e.key !== " " && e.key !== "Enter") return;
    e.preventDefault();
    if (down) void startTalk();
    else stopMic();
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-expanded={open}
        aria-controls="ops-assistant"
        className="btn btn-primary fixed right-6 bottom-6 z-40 shadow-lg"
      >
        Assistant
      </button>
      {open && (
        <aside
          id="ops-assistant"
          role="dialog"
          aria-label="Ops assistant"
          className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-line bg-bg shadow-2xl"
        >
          <header className="flex items-center gap-3 border-b border-line px-5 py-4">
            <div>
              <p className="eyebrow">Operations</p>
              <h2 className="font-display text-lg font-medium">Assistant</h2>
            </div>
            <button type="button" onClick={() => setOpen(false)} className="btn btn-ghost btn-sm ml-auto">
              Close<span className="sr-only"> assistant</span>
            </button>
          </header>

          <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4" aria-live="polite">
            {lines.length === 0 && (
              <p className="text-sm text-muted">
                Ask about cases: “Which urgent cases are open?”, “Who is on call in property management?”,
                “Dispatch the owner for this case.”
              </p>
            )}
            {lines.map((line, i) => (
              <div key={i} className={line.from === "you" ? "ml-8 text-right" : "mr-8"}>
                <p
                  className={`inline-block rounded-2xl px-3 py-2 text-sm ${line.from === "you" ? "bg-surface-strong" : "bg-surface"}`}
                >
                  {line.text}
                </p>
                {!!line.calls?.length && (
                  <ul className="mt-1 flex flex-wrap gap-1.5" aria-label="Tools used">
                    {line.calls.map((c, j) => (
                      <li
                        key={j}
                        className={`rounded-full px-2.5 py-1 font-mono text-[0.6875rem] leading-none ${c.ok ? (c.write ? "bg-brand text-brand-ink" : "bg-surface-strong text-ink") : "bg-urgent-soft text-urgent"}`}
                      >
                        {c.label}
                      </li>
                    ))}
                  </ul>
                )}
                {!!line.caseIds?.length && (
                  <p className="mt-1 flex flex-wrap gap-2 text-xs">
                    {line.caseIds.map((id) => (
                      <Link key={id} href={`/cases/${id}`} className="underline hover:text-ink">
                        Open {id}
                      </Link>
                    ))}
                  </p>
                )}
              </div>
            ))}
            {partial && <p className="ml-8 text-right text-sm text-muted">{partial}…</p>}
            {busy && <p className="text-sm text-muted">Thinking…</p>}
          </div>

          {pending && (
            <div className="border-t border-line bg-surface px-5 py-3" role="alertdialog" aria-label="Confirm action">
              <p className="text-sm font-medium">{pending.prompt}</p>
              <div className="mt-2 flex gap-2">
                <button type="button" disabled={busy} onClick={() => void send("", true)} className="btn btn-primary btn-sm">
                  Yes, do it
                </button>
                <button type="button" disabled={busy} onClick={() => void send("", false)} className="btn btn-ghost btn-sm">
                  Cancel
                </button>
              </div>
            </div>
          )}

          {error && <p className="px-5 pt-2 text-sm text-urgent" role="alert">{error}</p>}

          <form action={submit} className="flex gap-2 border-t border-line px-5 py-4">
            <button
              type="button"
              aria-pressed={talking}
              onPointerDown={() => void startTalk()}
              onPointerUp={stopMic}
              onPointerLeave={() => talking && stopMic()}
              onKeyDown={(e) => pttKey(e, true)}
              onKeyUp={(e) => pttKey(e, false)}
              className={`btn btn-sm ${talking ? "btn-primary" : "btn-ghost"}`}
            >
              {talking ? "Listening…" : "Hold to talk"}
            </button>
            <input ref={input} name="text" aria-label="Ask the assistant" placeholder="Type a question or command" className="field flex-1" />
            <button className="btn btn-primary btn-sm" disabled={busy}>Send</button>
          </form>
        </aside>
      )}
    </>
  );
}
