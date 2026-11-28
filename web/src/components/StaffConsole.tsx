"use client";

import { useEffect, useRef, useState } from "react";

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
          <h2 className="font-semibold">Transcript</h2>
          <span className={`text-xs ${connected ? "text-accent" : "text-urgent"}`}>{connected ? "live" : "offline"}</span>
          <button onClick={toggle} className="ml-auto rounded border border-accent px-3 py-1 text-sm text-accent">
            {mode === "auto" ? "Auto: agent speaks" : "Assist: you speak"}
          </button>
        </div>
        <div className="min-h-64 space-y-1 rounded border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-900">
          {transcript.map((line, i) => (
            <p key={i}>{line}</p>
          ))}
        </div>
        <form action={say} className="flex gap-2">
          <input name="text" placeholder="Simulate what the guest says" className="flex-1 rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" />
          <button className="rounded bg-accent px-4 font-semibold text-white">Say</button>
        </form>
      </section>
      <section className="space-y-2">
        <h2 className="font-semibold">Live tips</h2>
        {tips.map((tip, i) => (
          <div key={i} className="rounded border border-slate-200 bg-white p-3 text-sm dark:border-slate-800 dark:bg-slate-900">
            <span className="mr-2 text-xs uppercase text-slate-500">{tip.kind}</span>
            {tip.text}
            {tip.translation && <p className="mt-1 text-slate-500">{tip.translation}</p>}
          </div>
        ))}
      </section>
    </div>
  );
}
