"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";
import { VOICE_ENABLED } from "@/lib/features";

import { VoiceCall } from "./VoiceCall";

type Line = { from: "guest" | "agent"; text: string };

export function GuestChat({ reservationId, guestToken }: { reservationId: string; guestToken: string }) {
  const [lines, setLines] = useState<Line[]>([]);
  const [handover, setHandover] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function send(form: FormData) {
    const text = String(form.get("text") ?? "").trim();
    if (!text) return;
    setLines((l) => [...l, { from: "guest", text }]);
    setBusy(true);
    setFailed(false);
    const { data } = await browserApi.POST("/chat/{reservation_id}", {
      params: { path: { reservation_id: reservationId }, header: { "x-guest-token": guestToken } },
      body: { text },
    });
    setBusy(false);
    if (!data) setFailed(true);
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
        {busy && <p className="text-sm text-muted">…</p>}
        {failed && (
          <p role="alert" className="text-sm text-urgent">
            That did not send. Please try again.
          </p>
        )}
        {handover && <p className="text-sm text-muted">A colleague joins now.</p>}
      </div>
      <form action={send} className="flex gap-2">
        <input name="text" aria-label="Message" placeholder="Write a message" className="field flex-1" />
        <button className="btn btn-primary" disabled={busy}>Send</button>
      </form>
      {VOICE_ENABLED && <VoiceCall reservationId={reservationId} guestToken={guestToken} />}
    </div>
  );
}
