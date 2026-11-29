"use client";

import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { browserApi } from "@/lib/api";

import "./assistant.css";
import { useAssistant } from "./AssistantProvider";
import { ChatView } from "./ChatView";
import { TicMascot, type TicState } from "./TicMascot";

const HIDDEN = ["/g/", "/login", "/assistant"];
const NUDGE_AFTER_MS = 5000;
const NUDGE_WINDOW_MS = 4 * 3600 * 1000;
const LONG_PRESS_MS = 450;

export function TicLauncher() {
  const pathname = usePathname();
  const a = useAssistant();
  const [nudge, setNudge] = useState<string | null>(null);
  const nudged = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const longPress = useRef(false);
  const hidden = HIDDEN.some((p) => pathname.startsWith(p));

  useEffect(() => {
    if (hidden || nudged.current) return;
    const id = setTimeout(async () => {
      nudged.current = true;
      const { data } = await browserApi.GET("/radar");
      if (!data) return;
      const t = Date.parse(data.t);
      const due = [...data.above, ...data.below].filter((c) => {
        const at = c.due_at ? Date.parse(c.due_at) : NaN;
        return at >= t && at - t <= NUDGE_WINDOW_MS;
      }).length;
      if (due > 0) setNudge(`${due} case${due > 1 ? "s" : ""} due in the next 4 hours. Want a look?`);
    }, NUDGE_AFTER_MS);
    return () => clearTimeout(id);
  }, [hidden]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") a.setOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [a]);

  if (hidden) return null;

  const state: TicState = a.talking ? "listening" : a.speaking ? "speaking" : a.busy ? "thinking" : "idle";
  const bubble = a.step ?? (a.look ? `Looking at: ${a.look}` : a.open ? null : nudge);

  function down() {
    longPress.current = false;
    timer.current = setTimeout(() => {
      longPress.current = true;
      void a.startTalk();
    }, LONG_PRESS_MS);
  }
  function up() {
    if (timer.current) clearTimeout(timer.current);
    if (longPress.current) a.stopTalk();
  }

  return (
    <>
      <div className="fixed right-4 bottom-4 z-40 flex flex-col items-end gap-2 sm:right-6 sm:bottom-6">
        {bubble && (
          <div className="flex max-w-64 items-start gap-2 rounded-2xl bg-ink px-3 py-2 text-sm text-ink-inverse shadow-lg" role="status" aria-live="polite">
            <span>{bubble}</span>
            {a.look && !a.step && (
              <button type="button" onClick={() => a.setFollow(false)} className="shrink-0 font-mono text-xs underline">
                Stop
              </button>
            )}
            {!a.look && !a.step && nudge && (
              <>
                <button
                  type="button"
                  onClick={() => {
                    setNudge(null);
                    a.setOpen(true);
                    void a.send("What's open?");
                  }}
                  className="shrink-0 font-mono text-xs underline"
                >
                  Yes
                </button>
                <button type="button" onClick={() => setNudge(null)} aria-label="Dismiss" className="shrink-0 font-mono text-xs underline">
                  Dismiss
                </button>
              </>
            )}
          </div>
        )}
        <button
          type="button"
          aria-expanded={a.open}
          aria-controls="tic-panel"
          aria-label="Open Tic, the assistant. Hold to talk."
          onPointerDown={down}
          onPointerUp={up}
          onPointerLeave={up}
          onClick={() => {
            if (!longPress.current) a.setOpen(!a.open);
            longPress.current = false;
          }}
          className="rounded-full bg-bg p-1 shadow-lg ring-1 ring-line transition-transform hover:scale-105 focus-visible:ring-2 focus-visible:ring-ink"
        >
          <TicMascot state={state} tone={a.tone} levelRef={a.levelRef} size={64} />
        </button>
      </div>

      {a.open && (
        <aside
          id="tic-panel"
          role="dialog"
          aria-label="Tic, ops assistant"
          data-assistant
          className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-line bg-bg shadow-2xl"
        >
          <header className="flex items-center gap-3 border-b border-line px-5 py-3">
            <TicMascot state={state} tone={a.tone} levelRef={a.levelRef} size={40} />
            <div>
              <p className="eyebrow">Operations</p>
              <h2 className="font-display text-lg leading-tight font-medium">Tic</h2>
            </div>
            <label className="eyebrow ml-auto flex items-center gap-1.5">
              <input type="checkbox" checked={a.follow} onChange={(e) => a.setFollow(e.target.checked)} />
              Follow Tic
            </label>
            <button type="button" onClick={() => a.setOpen(false)} className="btn btn-ghost btn-sm">
              Close<span className="sr-only"> assistant</span>
            </button>
          </header>
          <div className="relative min-h-0 flex-1">
            <ChatView />
          </div>
        </aside>
      )}
    </>
  );
}
