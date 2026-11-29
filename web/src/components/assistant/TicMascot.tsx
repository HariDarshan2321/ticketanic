"use client";

import { useEffect, useRef } from "react";

import type { Tone } from "@/lib/assistant";

export type TicState = "idle" | "listening" | "thinking" | "speaking";

// Ticket-shaped body with side notches; lime #ddf299 and ink #121212 on purpose (brand), not theme tokens.
const BODY = "M14 12h52a6 6 0 0 1 6 6v13a7 7 0 0 0 0 14v13a6 6 0 0 1-6 6H14a6 6 0 0 1-6-6V45a7 7 0 0 0 0-14V18a6 6 0 0 1 6-6z";

export function TicMascot({
  state,
  tone,
  levelRef,
  size = 64,
}: {
  state: TicState;
  tone: Tone;
  levelRef?: React.RefObject<number>;
  size?: number;
}) {
  const root = useRef<SVGSVGElement>(null);
  const active = state === "listening" || state === "speaking";

  useEffect(() => {
    if (!active || !levelRef) return;
    const el = root.current;
    let raf = 0;
    const tick = () => {
      el?.style.setProperty("--lvl", String(levelRef.current ?? 0));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(raf);
      el?.style.setProperty("--lvl", "0");
    };
  }, [active, levelRef]);

  return (
    <svg
      ref={root}
      viewBox="0 0 80 80"
      width={size}
      height={size}
      className="tic"
      data-state={state}
      data-tone={tone}
      role="img"
      aria-label={`Tic, ${state}${tone === "serious" ? ", serious mode" : ""}`}
    >
      <circle className="tic-ring" cx="40" cy="40" r="37" fill="none" stroke="#121212" strokeWidth="2" />
      <g className="tic-body">
        <path d={BODY} fill="#ddf299" stroke="#121212" strokeWidth="3" strokeLinejoin="round" />
        <path d="M20 16v48" stroke="#121212" strokeOpacity=".18" strokeWidth="2" strokeDasharray="3 4" />
        <g className="tic-eyes">
          <ellipse className="tic-eye" cx="32" cy="36" rx="4" ry="5" fill="#121212" />
          <ellipse className="tic-eye" cx="50" cy="36" rx="4" ry="5" fill="#121212" />
        </g>
        {tone === "serious" ? (
          <path className="tic-mouth-flat" d="M33 52h16" stroke="#121212" strokeWidth="3" strokeLinecap="round" />
        ) : (
          <path className="tic-mouth" d="M33 50q8 7 16 0" fill="none" stroke="#121212" strokeWidth="3" strokeLinecap="round" />
        )}
        <ellipse className="tic-talk" cx="41" cy="52" rx="6" ry="4" fill="#121212" />
      </g>
    </svg>
  );
}
