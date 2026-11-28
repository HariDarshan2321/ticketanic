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
      <div className="card flex flex-wrap items-center gap-4">
        <span className="w-28 font-mono text-lg tabular-nums">{berlinTime(state.t)}</span>
        <input
          type="range"
          min={start}
          max={end}
          step={5 * 60 * 1000}
          defaultValue={Date.parse(state.t)}
          onMouseUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          onKeyUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          aria-label="Replay time"
          className="min-w-40 flex-1 accent-[var(--ink)]"
        />
        <button onClick={() => send({ play: !state.playing })} className="btn btn-primary">
          {state.playing ? "Pause" : "Play"}
        </button>
      </div>
      <ul className="space-y-2">
        {state.events.map((e) => (
          <li
            key={e.event_id}
            className={`flex items-start gap-3 flex-wrap rounded-xl p-3 text-sm sm:flex-nowrap ${e.fired ? "bg-brand text-brand-ink" : "bg-surface"}`}
          >
            <span className="w-24 shrink-0 font-mono text-xs opacity-70">{berlinTime(e.at)}</span>
            <span className="w-28 shrink-0 font-mono text-xs uppercase opacity-70">{e.kind}</span>
            <span className="min-w-0 basis-full sm:basis-auto sm:flex-1">{e.text}</span>
            {e.conditional && !e.fired && (
              <button onClick={() => send({ fire: e.event_id })} className="btn btn-ghost btn-sm">
                Fire
              </button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
