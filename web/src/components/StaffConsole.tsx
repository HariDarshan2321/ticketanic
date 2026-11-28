"use client";

import { useEffect, useRef, useState } from "react";

import { EmptyState } from "@/components/ui";
import { browserApi, type LiveClientMessage, type LiveServerMessage, type LiveTip, liveSocketUrl } from "@/lib/api";

// TODO(W8): transcript comes from Gradium STT, not a text box; tips update while the guest talks.
export function StaffConsole({ reservationId }: { reservationId: string }) {
  const socket = useRef<WebSocket | null>(null);
  const [mode, setMode] = useState<"auto" | "assist">("assist");
  const [transcript, setTranscript] = useState<string[]>([]);
  const [tips, setTips] = useState<LiveTip[]>([]);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let cancelled = false;
    // The socket runs on the API origin, so it authenticates with a short-lived ticket.
    browserApi.POST("/auth/live-ticket").then(({ data }) => {
      if (cancelled || !data) return;
      ws = new WebSocket(liveSocketUrl(reservationId, data.ticket));
      socket.current = ws;
      ws.onopen = () => setConnected(true);
      ws.onclose = () => setConnected(false);
      ws.onmessage = (event) => {
        const msg = JSON.parse(event.data) as LiveServerMessage;
        if (msg.type === "transcript" && msg.text) setTranscript((t) => [...t, msg.text as string]);
        if (msg.type === "tip" && msg.tip) setTips((t) => [...t, msg.tip as LiveTip]);
        if (msg.type === "mode" && msg.mode) setMode(msg.mode);
      };
    });
    return () => {
      cancelled = true;
      ws?.close();
    };
  }, [reservationId]);

  function send(message: LiveClientMessage) {
    socket.current?.send(JSON.stringify(message));
  }

  function say(form: FormData) {
    const text = String(form.get("text") ?? "").trim();
    if (text) send({ type: "transcript_final", text });
  }

  function toggle() {
    const next = mode === "auto" ? "assist" : "auto";
    setMode(next);
    send({ type: "set_mode", mode: next });
  }

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <section className="space-y-3">
        <div className="flex items-center gap-3">
          <h2 className="font-display text-lg font-medium">Transcript</h2>
          <span className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[0.6875rem] leading-none uppercase ${connected ? "bg-ok/15 text-ok" : "bg-urgent-soft text-urgent"}`}><span aria-hidden className="size-1.5 rounded-full bg-current" />{connected ? "live" : "offline"}</span>
          <button onClick={toggle} className="ml-auto btn btn-ghost btn-sm ml-auto">
            {mode === "auto" ? "Auto: agent speaks" : "Assist: you speak"}
          </button>
        </div>
        <div className="min-h-64 space-y-1 card text-sm">
          {transcript.length === 0 && <p className="text-muted">Waiting for the guest to speak.</p>}
          {transcript.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </div>
        <form action={say} className="flex gap-2">
          <input name="text" aria-label="Guest says" placeholder="Simulate what the guest says" className="field flex-1" />
          <button className="btn btn-primary">Say</button>
        </form>
      </section>
      <section className="space-y-2">
        <h2 className="font-display text-lg font-medium">Live tips</h2>
        {tips.length === 0 && <EmptyState title="No tips yet">Tips appear while the guest talks.</EmptyState>}
        {tips.map((tip, i) => (
          <div key={i} className="card text-sm">
            <span className="eyebrow mr-2">{tip.kind}</span>
            {tip.text}
            {tip.translation && <p className="mt-1 text-muted">{tip.translation}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}
