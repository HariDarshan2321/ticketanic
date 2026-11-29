"use client";

import { Fragment, useEffect, useRef, useState } from "react";

import { type OpsSource, MARKER } from "@/lib/assistant";

import { type Line, useAssistant } from "./AssistantProvider";
import { MemoryDrawer } from "./MemoryDrawer";

const SUGGESTIONS = ["What's open?", "Which urgent cases are open?", "Who's on call for heating?", "Look at the first one"];
const TYPE_MS = 18;

function useReveal(text: string, animate: boolean): string {
  const [n, setN] = useState(animate ? 0 : text.length);
  useEffect(() => {
    if (!animate || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let i = 0;
    const id = setInterval(() => {
      i += 2;
      setN(i);
      if (i >= text.length) clearInterval(id);
    }, TYPE_MS);
    return () => clearInterval(id);
  }, [text, animate]);
  return animate ? text.slice(0, Math.max(n, 0)) : text;
}

function Marked({ text, sources, onOpen }: { text: string; sources: OpsSource[]; onOpen: (s: OpsSource) => void }) {
  const parts = text.split(MARKER);
  return (
    <>
      {parts.map((part, i) =>
        i % 2 === 0 ? (
          <Fragment key={i}>{part}</Fragment>
        ) : (
          <Fragment key={i}>
            {part.split(/\s*,\s*/).map((n) => {
              const src = sources.find((s) => s.n === Number(n));
              return src ? (
                <button
                  key={n}
                  type="button"
                  onClick={() => onOpen(src)}
                  title={src.label}
                  aria-label={`Source ${n}: ${src.label}`}
                  className="mx-0.5 inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-brand px-1 align-baseline font-mono text-[0.6875rem] leading-none text-brand-ink hover:bg-ink hover:text-ink-inverse"
                >
                  {n}
                </button>
              ) : null;
            })}
          </Fragment>
        ),
      )}
    </>
  );
}

function Bubble({ line }: { line: Line }) {
  const { openSource } = useAssistant();
  const shown = useReveal(line.text, line.from === "assistant" && !!line.fresh);
  const done = shown.length >= line.text.length;
  const sources = line.sources ?? [];
  return (
    <div className={line.from === "you" ? "ml-8 text-right" : "mr-4"}>
      <p
        className={`inline-block rounded-2xl px-3 py-2 text-left text-sm ${line.from === "you" ? "bg-surface-strong" : "bg-surface"}`}
      >
        <Marked text={shown} sources={sources} onOpen={openSource} />
      </p>
      {!!line.calls?.length && (
        <ul className="mt-1 flex flex-wrap gap-1.5" aria-label="Steps Tic took">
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
      {done && sources.length > 0 && (
        <ul className="mt-1.5 flex flex-wrap gap-1.5" aria-label="Sources">
          {sources.map((s) => (
            <li key={s.n}>
              <button
                type="button"
                onClick={() => openSource(s)}
                className="inline-flex max-w-56 items-center gap-1.5 rounded-full bg-surface-strong px-2.5 py-1 text-xs hover:shadow-[inset_0_0_0_9999px_var(--hover)]"
              >
                <span className="font-mono text-[0.6875rem]">{s.n}</span>
                <span className="truncate">{s.label}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ChatView({ page = false }: { page?: boolean }) {
  const a = useAssistant();
  const end = useRef<HTMLDivElement>(null);
  const [memory, setMemory] = useState(false);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [a.lines.length, a.busy, a.step]);

  function submit(form: FormData, el: HTMLFormElement) {
    const text = String(form.get("text") ?? "").trim();
    if (text) void a.send(text);
    el.reset();
  }

  function pttKey(e: React.KeyboardEvent, down: boolean) {
    if (e.key !== " " && e.key !== "Enter") return;
    e.preventDefault();
    if (down) void a.startTalk();
    else a.stopTalk();
  }

  return (
    <div data-assistant className="relative flex h-full min-h-0 flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto px-5 py-4" aria-live="polite">
        {a.lines.length === 0 && (
          <div className="space-y-3">
            <p className="text-sm text-muted">Hi, I am Tic. Ask about cases, who is on call, or tell me what to do.</p>
            <ul className="flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <li key={s}>
                  <button type="button" onClick={() => void a.send(s)} className="btn btn-ghost btn-sm normal-case">
                    {s}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {a.lines.map((line, i) => (
          <Bubble key={i} line={line} />
        ))}
        {a.partial && <p className="ml-8 text-right text-sm text-muted">{a.partial}…</p>}
        {a.busy && (
          <p className="text-sm text-muted" role="status">
            {a.step ?? "Thinking…"}
          </p>
        )}
        <div ref={end} />
      </div>

      {a.pending && (
        <div className="border-t border-line bg-surface px-5 py-3" role="alertdialog" aria-label="Confirm action">
          <p className="text-sm font-medium">{a.pending.prompt}</p>
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={a.busy} onClick={() => void a.send("", true)} className="btn btn-primary btn-sm">
              Yes, do it
            </button>
            <button type="button" disabled={a.busy} onClick={() => void a.send("", false)} className="btn btn-ghost btn-sm">
              Cancel
            </button>
          </div>
        </div>
      )}

      {a.error && (
        <p className="px-5 pt-2 text-sm text-urgent" role="alert">
          {a.error}
        </p>
      )}

      <form
        onSubmit={(e) => {
          e.preventDefault();
          submit(new FormData(e.currentTarget), e.currentTarget);
        }}
        className="flex gap-2 border-t border-line px-5 py-4"
      >
        <button
          type="button"
          aria-pressed={a.talking}
          onPointerDown={() => void a.startTalk()}
          onPointerUp={a.stopTalk}
          onPointerLeave={() => a.talking && a.stopTalk()}
          onKeyDown={(e) => pttKey(e, true)}
          onKeyUp={(e) => pttKey(e, false)}
          className={`btn btn-sm ${a.talking ? "btn-primary" : "btn-ghost"}`}
        >
          {a.talking ? "Listening…" : "Hold to talk"}
        </button>
        <input name="text" aria-label="Ask Tic" placeholder="Type a question or command" className="field flex-1" autoComplete="off" />
        <button className="btn btn-primary btn-sm" disabled={a.busy}>
          Send
        </button>
      </form>
      <div className="flex items-center gap-3 border-t border-line px-5 py-2">
        <button type="button" onClick={() => setMemory(true)} className="eyebrow hover:text-ink">
          What I remember
        </button>
        <button type="button" onClick={a.newChat} className="eyebrow ml-auto hover:text-ink">
          New chat
        </button>
      </div>
      {memory && <MemoryDrawer onClose={() => setMemory(false)} floating={!page} />}
    </div>
  );
}
