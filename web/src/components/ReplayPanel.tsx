"use client";

import { useEffect, useState } from "react";

import { browserApi, type CaseSummary, type ReplayState, type Schemas } from "@/lib/api";
import { berlinTime } from "@/lib/format";
import { ownerName } from "@/lib/owner";

type Radar = Schemas["RadarResponse"];
type ReplayEvent = ReplayState["events"][number];

const STEP_MS = 60 * 1000;
const isProblem = (e: ReplayEvent) => e.kind === "guest_message" || e.kind === "phone_call";
const reservationOf = (e: ReplayEvent) => (e.refs as Record<string, string | undefined>).reservationResourceId;

/** Events a below-water case was opened for, that happened after its fix was due. */
function preventedBy(item: CaseSummary, events: ReplayEvent[]) {
  if (item.lane !== "below" || !item.due_at) return [];
  const due = Date.parse(item.due_at);
  return events.filter((e) => {
    const rsv = reservationOf(e);
    return rsv && item.scope_ids.includes(rsv) && Date.parse(e.at) > due;
  });
}

export function ReplayPanel({ initial, initialRadar }: { initial: ReplayState; initialRadar: Radar }) {
  const [state, setState] = useState(initial);
  const [radar, setRadar] = useState(initialRadar);
  const [scrub, setScrub] = useState(Date.parse(initial.t));
  const start = Date.parse(state.start);
  const end = Date.parse(state.end);
  const now = Date.parse(state.t);

  async function send(body: { t?: string; play?: boolean; fire?: string }) {
    const { data } = await browserApi.POST("/replay", { body });
    if (data) apply(data);
  }

  function apply(data: ReplayState) {
    setState(data);
    setScrub(Date.parse(data.t));
  }

  useEffect(() => {
    let cancelled = false;
    void browserApi.GET("/radar", { params: { query: { t: state.t } } }).then(({ data }) => {
      if (data && !cancelled) setRadar(data);
    });
    return () => {
      cancelled = true;
    };
  }, [state.t]);

  useEffect(() => {
    if (!state.playing) return;
    const id = setInterval(async () => {
      const { data } = await browserApi.GET("/replay");
      if (data) apply(data);
    }, 1000);
    return () => clearInterval(id);
  }, [state.playing]);

  const happened = state.events.filter((e) => Date.parse(e.at) <= now && (!e.conditional || e.fired));
  const cases = [...radar.below, ...radar.above];
  const preventedIds = new Set(cases.flatMap((c) => preventedBy(c, happened).map((e) => e.event_id)));
  const leftLines = [...happened].reverse().slice(0, 6);
  const optional = state.events.filter((e) => e.conditional && !e.fired);

  return (
    <div className="space-y-6">
      <div className="card flex flex-wrap items-center gap-4">
        <span className="shrink-0 font-display text-4xl font-medium tabular-nums">{berlinTime(new Date(scrub).toISOString())}</span>
        <input
          type="range"
          min={start}
          max={end}
          step={STEP_MS}
          value={scrub}
          onChange={(e) => setScrub(Number(e.currentTarget.value))}
          onPointerUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          onKeyUp={(e) => send({ t: new Date(Number(e.currentTarget.value)).toISOString() })}
          aria-label="Replay time"
          className="min-w-40 flex-1 accent-[var(--ink)]"
        />
        <button onClick={() => send({ play: !state.playing })} className="btn btn-primary">
          {state.playing ? "Pause" : "Play"}
        </button>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-label="Without Ticketanic" className="rounded-card border border-line p-5 sm:p-6">
          <div className="eyebrow">Without Ticketanic</div>
          <h2 className="mt-1 font-display text-2xl font-medium">What happened in the data</h2>
          {leftLines.length === 0 ? (
            <p className="mt-6 text-xl text-muted">Quiet so far.</p>
          ) : (
            <ol className="mt-5 space-y-3">
              {leftLines.map((e) => {
                const hurts = isProblem(e);
                return (
                  <li key={e.event_id} className={`rounded-xl p-4 ${hurts ? "bg-urgent-soft" : "bg-surface"}`}>
                    <div className="font-mono text-sm text-muted">
                      {berlinTime(e.at)} · {e.kind.replaceAll("_", " ")}
                      {preventedIds.has(e.event_id) && <span className="ml-2 rounded-full bg-brand px-2 py-0.5 text-brand-ink">avoidable</span>}
                    </div>
                    <p className={`mt-1 text-lg leading-snug sm:text-xl ${hurts ? "text-urgent" : ""}`}>{e.text}</p>
                  </li>
                );
              })}
            </ol>
          )}
        </section>

        <section aria-label="With Ticketanic" className="rounded-card bg-surface p-5 sm:p-6">
          <div className="eyebrow">With Ticketanic</div>
          <h2 className="mt-1 font-display text-2xl font-medium">The radar at the same time</h2>
          <ul className="mt-5 space-y-3">
            {cases.map((c) => (
              <CaseState key={c.case_id} item={c} prevented={preventedBy(c, happened)} />
            ))}
          </ul>
        </section>
      </div>

      {optional.length > 0 && (
        <details className="card">
          <summary className="cursor-pointer font-medium">Events that only happen when someone acts ({optional.length})</summary>
          <ul className="mt-3 space-y-2">
            {optional.map((e) => (
              <li key={e.event_id} className="flex flex-wrap items-start gap-3 text-sm sm:flex-nowrap">
                <span className="w-20 shrink-0 font-mono text-xs opacity-70">{berlinTime(e.at)}</span>
                <span className="min-w-0 flex-1">{e.text}</span>
                <button onClick={() => send({ fire: e.event_id })} className="btn btn-ghost btn-sm">
                  Fire
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function CaseState({ item, prevented }: { item: CaseSummary; prevented: ReplayEvent[] }) {
  const guestLine = prevented.findLast(isProblem);
  return (
    <li className={`rounded-xl p-4 ${guestLine ? "bg-brand text-brand-ink" : "bg-bg"}`}>
      <div className="font-mono text-sm opacity-70">
        {item.lane === "below" ? "Spotted before the guest wrote" : "Guest wrote"}{item.due_at && ` · fix by ${berlinTime(item.due_at)}`}
      </div>
      <p className="mt-1 font-display text-xl leading-snug font-medium">{item.title}</p>
      {item.next_step && <p className="mt-1 text-lg">{item.next_step}</p>}
      <p className="mt-2 text-sm opacity-80">Owner: {ownerName(item.owner)}</p>
      {guestLine && (
        <div className="mt-3 border-t border-brand-ink/15 pt-3">
          <div className="font-display text-2xl font-semibold">Prevented</div>
          <p className="mt-1 text-lg line-through opacity-70">
            {berlinTime(guestLine.at)} “{guestLine.text}”
          </p>
        </div>
      )}
    </li>
  );
}
