"use client";

import { useEffect, useState } from "react";

import { browserApi, type CaseSummary, type Schemas } from "@/lib/api";
import { filterCases, filterLabel, hasFilters } from "@/lib/assistant";
import { berlinTime } from "@/lib/format";

import "./assistant.css";
import { useAssistant } from "./AssistantProvider";
import { ChatView } from "./ChatView";
import { CaseCard } from "../CaseCard";
import { EvidenceChip } from "../EvidenceChip";
import { TicMascot, type TicState } from "./TicMascot";

type Radar = Schemas["RadarResponse"];
type FullCase = Schemas["Case"];

export function AssistantPage({ initial }: { initial: Radar }) {
  const a = useAssistant();
  const [radar, setRadar] = useState(initial);

  useEffect(() => {
    const poll = setInterval(async () => {
      const { data } = await browserApi.GET("/radar");
      if (data) setRadar(data);
    }, 4000);
    return () => clearInterval(poll);
  }, []);

  const now = Date.parse(radar.t);
  const all: CaseSummary[] = [...radar.above, ...radar.below];
  const shown = filterCases(all, a.view.filters, now);
  const state: TicState = a.talking ? "listening" : a.speaking ? "speaking" : a.busy ? "thinking" : "idle";

  return (
    <div className="grid gap-6 lg:h-[calc(100vh-9rem)] lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
      <section aria-label="Conversation with Tic" className="card flex min-h-[32rem] flex-col overflow-hidden p-0 lg:min-h-0">
        <header className="flex items-center gap-3 border-b border-line px-5 py-3">
          <TicMascot state={state} tone={a.tone} levelRef={a.levelRef} size={44} />
          <div>
            <p className="eyebrow">Operations</p>
            <h1 className="font-display text-xl leading-tight font-medium">Tic</h1>
          </div>
          <label className="eyebrow ml-auto flex items-center gap-1.5">
            <input type="checkbox" checked={a.follow} onChange={(e) => a.setFollow(e.target.checked)} />
            Follow Tic
          </label>
        </header>
        <div className="relative min-h-0 flex-1">
          <ChatView page />
        </div>
      </section>

      <section aria-label="What Tic is looking at" className="min-h-0 space-y-4 overflow-y-auto">
        <div className="flex flex-wrap items-center gap-3">
          <p className="eyebrow">Radar · {berlinTime(radar.t)}</p>
          <p className="font-mono text-xs text-muted">
            {hasFilters(a.view.filters) ? `Filter: ${filterLabel(a.view.filters)}` : "All open cases"} · {shown.length}
          </p>
          {a.look && (
            <p className="ml-auto rounded-full bg-brand px-3 py-1 font-mono text-xs text-brand-ink" role="status">
              Tic is looking at: {a.look}
            </p>
          )}
        </div>
        {a.view.caseId ? (
          <CaseMini id={a.view.caseId} />
        ) : (
          <ul className="grid gap-3 xl:grid-cols-2">
            {shown.map((c) => (
              <li key={c.case_id}>
                <CaseCard item={c} now={now} />
              </li>
            ))}
            {shown.length === 0 && <li className="text-sm text-muted">No open case matches this filter.</li>}
          </ul>
        )}
        {a.view.caseId && (
          <ul className="grid gap-3 xl:grid-cols-2" aria-label="Other cases">
            {shown
              .filter((c) => c.case_id !== a.view.caseId)
              .slice(0, 4)
              .map((c) => (
                <li key={c.case_id}>
                  <CaseCard item={c} now={now} />
                </li>
              ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function CaseMini({ id }: { id: string }) {
  const [item, setItem] = useState<FullCase | null>(null);

  useEffect(() => {
    let live = true;
    void browserApi.GET("/cases/{case_id}", { params: { path: { case_id: id } } }).then(({ data }) => {
      if (live && data) setItem(data);
    });
    return () => {
      live = false;
    };
  }, [id]);

  if (!item) return <p className="text-sm text-muted">Loading case…</p>;
  return (
    <article data-case-card={item.case_id} className="card space-y-4">
      <header>
        <p className="eyebrow">Case {item.case_id}</p>
        <h2 className="font-display text-xl font-medium">{item.title}</h2>
      </header>
      <div data-hl="owner" className="rounded-lg bg-brand p-3 text-brand-ink">
        <p className="font-mono text-xs uppercase">Owner · next step</p>
        <p className="mt-1 font-medium">{item.owner.person ?? item.owner.team}</p>
        <p className="text-sm">{item.next_step}</p>
      </div>
      <ol className="divide-y divide-line rounded-lg border border-line">
        {item.steps.map((s) => (
          <li key={s.id} data-hl="steps" data-hl-ref={s.id} className="flex gap-3 p-3 text-sm">
            <span className="w-14 shrink-0 font-mono text-xs uppercase">{s.state ?? "todo"}</span>
            <span>{s.text}</span>
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap gap-2">
        {item.evidence.map((e) => (
          <span key={`${e.source_file}/${e.source_id}`} data-hl="evidence" data-hl-ref={`${e.source_file}/${e.source_id}`} className="rounded-full">
            <EvidenceChip evidence={e} />
          </span>
        ))}
      </div>
      <p data-hl="guest_line" className="rounded-lg bg-surface-strong p-3 text-sm">
        <span className="eyebrow block">What the guest hears</span>
        {item.guest_line ?? "Nothing yet."}
      </p>
    </article>
  );
}
