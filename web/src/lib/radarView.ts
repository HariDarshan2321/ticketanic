import type { CaseSummary } from "@/lib/api";

export const SOON_MS = 30 * 60000;

export type ViewFilters = { city: string | null; scope: string | null; unassigned: boolean; soon: boolean };

export function viewFromParams(p: URLSearchParams): ViewFilters {
  return { city: p.get("city"), scope: p.get("scope"), unassigned: p.get("unassigned") === "true", soon: p.get("soon") === "true" };
}

export function applyView(cases: CaseSummary[], v: ViewFilters, now: number): CaseSummary[] {
  return cases.filter(
    (c) =>
      (!v.city || c.city === v.city) &&
      (!v.scope || c.scope === v.scope) &&
      (!v.unassigned || !c.owner.person) &&
      (!v.soon || (c.due_at != null && Date.parse(c.due_at) - now < SOON_MS)),
  );
}

export type Urgency = "late" | "soon" | "ok";

export function urgency(c: CaseSummary, now: number): Urgency {
  if (!c.due_at) return "ok";
  const left = Date.parse(c.due_at) - now;
  return left < 0 ? "late" : left < SOON_MS ? "soon" : "ok";
}
