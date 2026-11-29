"use client";

import { useEffect, useRef } from "react";

import { useAssistant, type Voice } from "./AssistantProvider";

const LABEL: Record<Voice, string> = {
  idle: "Tap to talk, or hold Space",
  listening: "Listening…",
  thinking: "Thinking…",
  speaking: "Speaking, tap or talk to interrupt",
};
const RING_R = 46;
const RING_LEN = 2 * Math.PI * RING_R;

function Orb({ voice, size }: { voice: Voice; size: number }) {
  const { levelRef, countdownRef, userSpeaking } = useAssistant();
  const root = useRef<HTMLDivElement>(null);
  const ring = useRef<SVGCircleElement>(null);
  const live = voice === "listening" || voice === "speaking";

  useEffect(() => {
    const el = root.current;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    const tick = () => {
      el?.style.setProperty("--lvl", reduce ? "0" : String(levelRef.current ?? 0));
      ring.current?.setAttribute("stroke-dashoffset", String(RING_LEN * (1 - (countdownRef.current ?? 0))));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      el?.style.setProperty("--lvl", "0");
    };
  }, [levelRef, countdownRef]);

  return (
    <div
      ref={root}
      className="voice-orb relative grid place-items-center"
      data-voice={voice}
      data-live={live}
      style={{ width: size, height: size }}
      aria-hidden
    >
      <span className="voice-orb-halo" />
      <span className="voice-orb-core" />
      <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" width={size} height={size}>
        <circle
          ref={ring}
          cx="50"
          cy="50"
          r={RING_R}
          fill="none"
          stroke="#121212"
          strokeWidth="3"
          strokeLinecap="round"
          strokeDasharray={RING_LEN}
          strokeDashoffset={RING_LEN}
          opacity={voice === "listening" && userSpeaking ? 0.85 : 0}
        />
      </svg>
    </div>
  );
}

export function VoiceDock({ large = false }: { large?: boolean }) {
  const a = useAssistant();
  const size = large ? 132 : 96;
  const interruptible = a.voice === "speaking" || a.voice === "thinking";

  return (
    <section
      aria-label="Voice"
      className="flex items-center gap-4 border-t border-line bg-surface px-5 py-3"
    >
      <Orb voice={a.voice} size={size} />
      <div className="min-w-0 flex-1 space-y-2">
        <p className="font-mono text-xs uppercase" role="status" aria-live="polite">
          {a.userSpeaking && a.voice === "listening" ? "Listening…" : LABEL[a.voice]}
        </p>
        <p className="min-h-5 truncate text-sm text-muted" aria-label="Live transcript">
          {a.partial || (a.talking && a.voice === "listening" ? "Say something…" : "")}
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            aria-pressed={a.talking}
            onClick={() => void a.toggleTalk()}
            className={`btn ${a.talking ? "btn-primary" : "btn-ghost"} h-11 px-5`}
          >
            {a.talking ? "Tap to stop" : "Tap to talk"}
          </button>
          {interruptible && (
            <button type="button" onClick={a.interrupt} className="btn btn-ghost h-11 px-4">
              Stop
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
