"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";

const PRIORITIES = ["urgent", "high", "medium", "low"];
const SCOPES = [
  ["reservation", "Stay"],
  ["unit", "Flat"],
  ["building", "Building"],
] as const;
const FILTER_PARAMS = ["lane", "priority", "team", "owner", "overdue", "query", "city", "scope", "unassigned", "soon"];

export type Counts = { overdue: number; soon: number; unassigned: number };

export function RadarFilterBar({ cities, counts }: { cities: string[]; counts: Counts }) {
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

  const chip = (selected: boolean) =>
    `inline-flex h-9 items-center gap-1.5 rounded-full px-3.5 font-mono text-xs uppercase transition-shadow hover:shadow-[inset_0_0_0_9999px_var(--hover)] ${
      selected ? "bg-ink text-bg" : "bg-surface-strong text-ink"
    }`;
  const field = "h-9 rounded-lg bg-surface-strong px-2 text-sm";
  const toggles: [string, string, number][] = [
    ["overdue", "Overdue", counts.overdue],
    ["soon", "Due in 30 min", counts.soon],
    ["unassigned", "No person yet", counts.unassigned],
  ];

  return (
    <div className="mb-6 space-y-3" role="search" aria-label="Filter cases">
      <div className="flex flex-wrap items-center gap-2">
        {toggles.map(([key, label, n]) => (
          <button key={key} type="button" className={chip(on(key))} aria-pressed={on(key)} onClick={() => set(key, "true")}>
            {label} <span className="tabular-nums">{n}</span>
          </button>
        ))}
        {active && (
          <button type="button" className="h-9 px-2 font-mono text-xs text-muted uppercase underline" onClick={() => router.replace(path, { scroll: false })}>
            Clear
          </button>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Search cases"
          placeholder="Search title or next step"
          defaultValue={params.get("query") ?? ""}
          onChange={(e) => set("query", e.target.value.trim() || null)}
          className={`${field} min-w-0 flex-1 sm:max-w-xs`}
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
      </div>
    </div>
  );
}
