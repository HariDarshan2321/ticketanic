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
      <div className="min-h-64 space-y-2 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
        {lines.map((line, i) => (
          <p key={i} className={line.from === "guest" ? "text-right" : "text-accent"}>
            {line.text}
          </p>
        ))}
        {handover && <p className="text-sm text-slate-500">A colleague joins now.</p>}
      </div>
      <form action={send} className="flex gap-2">
        <input name="text" placeholder="Write a message" className="flex-1 rounded border border-slate-300 px-3 py-2 dark:border-slate-700 dark:bg-slate-900" />
        <button className="rounded bg-accent px-4 font-semibold text-white">Send</button>
      </form>
      <button disabled className="w-full rounded-full bg-slate-300 py-4 text-lg font-bold text-white dark:bg-slate-700">
        Call (voice comes with Gradium)
      </button>
    </div>
  );
}
