"use client";

import { useState } from "react";

import { browserApi, type ReplayState } from "@/lib/api";
import { berlinTime } from "@/lib/format";

// TODO(W5): split screen "today" vs "with Ticketanic" driven by /radar?t=.
export function ReplayPanel({ initial }: { initial: ReplayState }) {
  const [state, setState] = useState(initial);
  const start = Date.parse(state.start);
  const end = Date.parse(state.end);

  async function send(body: { t?: string; play?: boolean; fire?: string }) {
    const { data } = await browserApi.POST("/replay", { body });
    if (data) setState(data);
  }

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <span className="w-28 font-mono text-lg">{berlinTime(state.t)}</span>
        <input
          type="range"
          min={start}
          max={end}
          step={5 * 60 * 1000}
          defaultValue={Date.parse(state.t)}
          onMouseUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          onKeyUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          className="flex-1 accent-accent"
        />
        <button onClick={() => send({ play: !state.playing })} className="rounded bg-accent px-4 py-2 text-sm font-semibold text-white">
          {state.playing ? "Pause" : "Play"}
        </button>
      </div>
      <ul className="space-y-2">
        {state.events.map((e) => (
          <li
            key={e.event_id}
            className={`flex items-start gap-3 rounded border p-3 text-sm dark:border-slate-800 ${e.fired ? "border-accent bg-accent-soft/40" : "border-slate-200"}`}
          >
            <span className="w-24 shrink-0 font-mono text-slate-500">{berlinTime(e.at)}</span>
            <span className="w-28 shrink-0 text-xs uppercase text-slate-500">{e.kind}</span>
            <span className="flex-1">{e.text}</span>
            {e.conditional && !e.fired && (
              <button onClick={() => send({ fire: e.event_id })} className="rounded border border-accent px-2 py-1 text-xs text-accent">
                Fire
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
