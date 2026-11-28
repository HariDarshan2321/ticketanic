"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";

type Line = { from: "guest" | "agent"; text: string };

// TODO(W7): big Call button -> Gradium STT/TTS via /voice/token and /live (A2, A7).
export function GuestChat({ reservationId }: { reservationId: string }) {
  const [lines, setLines] = useState<Line[]>([]);
  const [handover, setHandover] = useState(false);

  async function send(form: FormData) {
    const text = String(form.get("text") ?? "").trim();
    if (!text) return;
    setLines((l) => [...l, { from: "guest", text }]);
    const { data } = await browserApi.POST("/chat/{reservation_id}", {
      params: { path: { reservation_id: reservationId } },
      body: { text },
    });
    if (data) {
      setLines((l) => [...l, { from: "agent", text: data.reply }]);
      setHandover(data.handover);
    }
  }

  return (
    <div className="mx-auto max-w-md space-y-3">
      <div className="card flex min-h-64 flex-col gap-2" aria-live="polite">
        {lines.length === 0 && <p className="m-auto text-sm text-muted">Write to us. We answer in seconds, in your language.</p>}
        {lines.map((line, i) => (
          <p key={i} className={`max-w-[85%] rounded-2xl px-3 py-2 ${line.from === "guest" ? "ml-auto bg-ink text-ink-inverse" : "bg-bg"}`}>
            {line.text}
          </p>
        ))}
        {handover && <p className="text-sm text-muted">A colleague joins now.</p>}
      </div>
      <form action={send} className="flex gap-2">
        <input name="text" aria-label="Message" placeholder="Write a message" className="field flex-1" />
        <button className="btn btn-primary">Send</button>
      </form>
      <button disabled className="btn btn-secondary h-14 w-full rounded-full text-sm">
        Call (voice comes with Gradium)
      </button>
    </div>
  );
}
