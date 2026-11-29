"use client";

import { type ReactNode, useRef, useState } from "react";

import { browserApi, nightBriefAudio, unwrap, type NightBrief, type PcmChunk } from "@/lib/api";

const AT = "22:00";

export function NightBriefButton({ meta }: { meta: ReactNode }) {
  const [brief, setBrief] = useState<NightBrief | null>(null);
  const [line, setLine] = useState(-1);
  const [busy, setBusy] = useState(false);
  const ctx = useRef<AudioContext | null>(null);

  function speakInBrowser(sentences: string[]) {
    sentences.forEach((s, i) => {
      const u = new SpeechSynthesisUtterance(s);
      u.lang = "en-GB";
      u.onstart = () => setLine(i);
      if (i === sentences.length - 1) u.onend = () => setLine(-1);
      window.speechSynthesis.speak(u);
    });
  }

  function playPcm(chunks: PcmChunk[], sentences: string[]) {
    const audio = (ctx.current ??= new AudioContext());
    const start = audio.currentTime;
    let at = start;
    for (const c of chunks) {
      const bytes = Uint8Array.from(atob(c.audio_b64), (ch) => ch.charCodeAt(0));
      const pcm = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2));
      const buf = audio.createBuffer(1, pcm.length, c.sample_rate);
      buf.getChannelData(0).set(Float32Array.from(pcm, (s) => s / 32768));
      const src = audio.createBufferSource();
      src.buffer = buf;
      src.connect(audio.destination);
      src.start(at);
      at += buf.duration;
    }
    // Gradium sends no per-sentence timing, so captions advance by sentence length.
    const total = at - start;
    const chars = sentences.reduce((n, s) => n + s.length, 0) || 1;
    let t = 0;
    sentences.forEach((s, i) => {
      setTimeout(() => setLine(i), t * 1000);
      t += (total * s.length) / chars;
    });
    setTimeout(() => setLine(-1), total * 1000);
  }

  async function play() {
    setBusy(true);
    try {
      const b = await unwrap(browserApi.GET("/briefs/night", { params: { query: { at: AT } } }));
      setBrief(b);
      const chunks = await nightBriefAudio(AT);
      if (chunks.length) playPcm(chunks, b.sentences);
      else speakInBrowser(b.sentences);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="radar-brief space-y-3">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <button type="button" className="btn btn-primary" onClick={play} disabled={busy}>
          {busy ? "Loading…" : "Night brief ▶"}
        </button>
        {meta}
      </div>
      {brief && (
        <ol className="card space-y-1 text-sm" aria-live="polite">
          {brief.sentences.map((s, i) => (
            <li key={i} className={i === line ? "font-medium text-ink" : "text-muted"}>
              {s}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
