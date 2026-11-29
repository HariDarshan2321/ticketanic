"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { browserApi, type CaseSummary, type Schemas } from "@/lib/api";
import { filterCases, filterLabel, filtersFromParams, hasFilters } from "@/lib/assistant";
import { berlinTime } from "@/lib/format";

import { applyView, urgency, viewFromParams } from "@/lib/radarView";

import { CaseCard } from "./CaseCard";
import { NightBriefButton } from "./NightBriefButton";
import { RadarFilterBar } from "./RadarFilterBar";
import { EmptyState, SectionTitle } from "./ui";

type Radar = Schemas["RadarResponse"];

const POLL_MS = 4000;

export function RadarLive({ initial }: { initial: Radar }) {
  const [radar, setRadar] = useState(initial);
  const [fetchedAt, setFetchedAt] = useState(() => Date.now());
  const [wall, setWall] = useState(() => Date.now());
  const params = useSearchParams();
  const filters = useMemo(() => filtersFromParams(new URLSearchParams(params.toString())), [params]);

  useEffect(() => {
    const poll = setInterval(async () => {
      const { data } = await browserApi.GET("/radar");
      if (data) {
        setRadar(data);
        setFetchedAt(Date.now());
      }
    }, POLL_MS);
    const tick = setInterval(() => setWall(Date.now()), 1000);
    return () => {
      clearInterval(poll);
      clearInterval(tick);
    };
  }, []);

  // Radar time is replay time; advance it by wall time between polls so countdowns tick.
  const now = Date.parse(radar.t) + Math.max(0, wall - fetchedAt);
  const view = viewFromParams(new URLSearchParams(params.toString()));
  const all = [...radar.above, ...radar.below];
  const cities = [...new Set(all.flatMap((c) => (c.city ? [c.city] : [])))].sort();
  const counts = {
    overdue: all.filter((c) => urgency(c, now) === "late").length,
    soon: all.filter((c) => urgency(c, now) === "soon").length,
    unassigned: all.filter((c) => !c.owner.person).length,
  };
  const pick = (list: CaseSummary[]) => applyView(filterCases(list, filters, now), view, now);
  const above = filters.lane === "below" ? [] : pick(radar.above);
  const below = filters.lane === "above" ? [] : pick(radar.below);
  const filtered = params.size > 0;

  return (
    <>
      <RadarFilterBar
        cities={cities}
        counts={counts}
        brief={<NightBriefButton meta={
          <p className="font-mono text-xs text-muted">Radar time {berlinTime(new Date(now).toISOString())} · updates every 4 s{hasFilters(filters) && ` · Filter: ${filterLabel(filters)}`}</p>
        } />}
      />
      <div className="radar-lanes grid min-w-0 gap-6 md:grid-cols-2 lg:gap-8">
        <Lane title="Above water" hint="A guest wrote" empty="No guest is waiting for an answer." cases={above} now={now} filtered={filtered} />
        <Lane title="Below water" hint="No guest has written yet" empty="Nothing found in the data right now." cases={below} now={now} filtered={filtered} />
      </div>
    </>
  );
}

function Lane({ title, hint, empty, cases, now, filtered }: { title: string; hint: string; empty: string; cases: CaseSummary[]; now: number; filtered: boolean }) {
  return (
    <section aria-label={title} className="radar-lane min-w-0">
      <SectionTitle title={title} count={cases.length} hint={hint} />
      {cases.length === 0 ? (
        <EmptyState title={filtered ? "No case matches" : "All clear"}>{filtered ? "Clear a filter to see more." : empty}</EmptyState>
      ) : (
        <ul className="space-y-3">
          {cases.map((item) => (
            <li key={item.case_id}>
              <CaseCard item={item} now={now} variant="radar" />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
