"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState } from "react";

import { browserApi, type CaseSummary, type Schemas } from "@/lib/api";
import { filterCases, filterLabel, filtersFromParams, hasFilters } from "@/lib/assistant";
import { berlinTime } from "@/lib/format";

import { CaseCard } from "./CaseCard";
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
  const above = filters.lane === "below" ? [] : filterCases(radar.above, filters, now);
  const below = filters.lane === "above" ? [] : filterCases(radar.below, filters, now);

  return (
    <>
      <p className="mb-6 font-mono text-xs text-muted">Radar time {berlinTime(new Date(now).toISOString())} · updates every 4 s{hasFilters(filters) && ` · Filter: ${filterLabel(filters)}`}</p>
      <div className="grid gap-8 md:grid-cols-2">
        <Lane title="Above water" hint="A guest wrote" empty="No guest is waiting for an answer." cases={above} now={now} />
        <Lane title="Below water" hint="No guest has written yet" empty="Nothing found in the data right now." cases={below} now={now} />
      </div>
    </>
  );
}

function Lane({ title, hint, empty, cases, now }: { title: string; hint: string; empty: string; cases: CaseSummary[]; now: number }) {
  return (
    <section aria-label={title}>
      <SectionTitle title={title} count={cases.length} hint={hint} />
      {cases.length === 0 ? (
        <EmptyState title="All clear">{empty}</EmptyState>
      ) : (
        <ul className="space-y-3">
          {cases.map((item) => (
            <li key={item.case_id}>
              <CaseCard item={item} now={now} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
