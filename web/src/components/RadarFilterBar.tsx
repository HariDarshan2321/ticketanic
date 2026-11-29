"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

const PRIORITIES = ["urgent", "high", "medium", "low"];
const SCOPES = [
  ["reservation", "Stay"],
  ["unit", "Flat"],
  ["building", "Building"],
] as const;
const FILTER_PARAMS = ["lane", "priority", "team", "owner", "overdue", "query", "city", "scope", "unassigned", "soon"];

export type Counts = { overdue: number; soon: number; unassigned: number };

export function RadarFilterBar({ cities, counts, brief }: { cities: string[]; counts: Counts; brief: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const params = useSearchParams();

  const set = (key: string, value: string | null) => {
    const p = new URLSearchParams(params.toString());
    if (!value || p.get(key) === value) p.delete(key);
    else p.set(key, value);
    const q = p.toString();
    router.replace(q ? `${path}?${q}` : path, { scroll: false });
  };
  const on = (key: string) => params.get(key) === "true";
  const active = FILTER_PARAMS.some((k) => params.has(k));

  const field = "h-11 max-w-full rounded-lg bg-surface-strong px-3 text-sm";
  const toggles: [string, string, number][] = [
    ["overdue", "Overdue", counts.overdue],
    ["soon", "Due in 30 min", counts.soon],
    ["unassigned", "No person yet", counts.unassigned],
  ];

  return (
    <>
      <div className="radar-counts grid grid-cols-3 gap-2 sm:gap-3" role="group" aria-label="Case status filters">
        {toggles.map(([key, label, n]) => (
          <button key={key} type="button" className="radar-count" data-overdue={key === "overdue" && n > 0 || undefined}
            aria-label={`${label} ${n}`} aria-pressed={on(key)} onClick={() => set(key, "true")}>
            <span className="font-display text-2xl leading-none font-semibold tabular-nums sm:text-3xl">{n}</span>
            <span className="text-xs leading-snug sm:text-sm">{label}</span>
          </button>
        ))}
      </div>
      {brief}
      <div className="radar-filters flex min-w-0 flex-wrap items-center gap-2.5" role="search" aria-label="Filter cases">
        <input
          type="search"
          aria-label="Search cases"
          placeholder="Search title or next step"
          defaultValue={params.get("query") ?? ""}
          onChange={(e) => set("query", e.target.value.trim() || null)}
          className={`${field} min-w-0 basis-full sm:basis-64 sm:flex-1 sm:max-w-md`}
        />
        <select aria-label="Priority" value={params.get("priority") ?? ""} onChange={(e) => set("priority", e.target.value)} className={`${field} capitalize`}>
          <option value="">Any priority</option>
          {PRIORITIES.map((p) => (
            <option key={p} value={p}>
              {p}
            </option>
          ))}
        </select>
        <select aria-label="Scope" value={params.get("scope") ?? ""} onChange={(e) => set("scope", e.target.value)} className={field}>
          <option value="">Any scope</option>
          {SCOPES.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        {cities.length > 1 && (
          <select aria-label="City" value={params.get("city") ?? ""} onChange={(e) => set("city", e.target.value)} className={field}>
            <option value="">Any city</option>
            {cities.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        )}
        {active && (
          <button type="button" className="h-11 px-2 font-mono text-xs text-muted uppercase underline" onClick={() => router.replace(path, { scroll: false })}>
            Clear
          </button>
        )}
      </div>
    </>
  );
}
