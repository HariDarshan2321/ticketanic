import type { CaseSummary, Schemas } from "@/lib/api";

export type UiAction = Schemas["UiAction"];
export type OpsSource = Schemas["OpsSource"];
export type MemoryItem = Schemas["MemoryItem"];
export type Tone = Schemas["OpsTurnResponse"]["tone"];

export type RadarFilters = {
  lane?: string | null;
  priority?: string | null;
  team?: string | null;
  owner?: string | null;
  overdue?: boolean | null;
  query?: string | null;
};

export const FILTER_KEYS = ["lane", "priority", "team", "owner", "overdue", "query"] as const;

export function filtersFromAction(a: UiAction): RadarFilters {
  return Object.fromEntries(FILTER_KEYS.map((k) => [k, a[k] ?? null])) as RadarFilters;
}

export function filtersToQuery(f: RadarFilters): string {
  const p = new URLSearchParams();
  for (const k of FILTER_KEYS) {
    const v = f[k];
    if (v !== null && v !== undefined && v !== "" && v !== false) p.set(k, String(v));
  }
  return p.toString();
}

export function filtersFromParams(p: URLSearchParams): RadarFilters {
  return {
    lane: p.get("lane"),
    priority: p.get("priority"),
    team: p.get("team"),
    owner: p.get("owner"),
    overdue: p.get("overdue") === "true",
    query: p.get("query"),
  };
}

export function hasFilters(f: RadarFilters): boolean {
  return FILTER_KEYS.some((k) => f[k] !== null && f[k] !== undefined && f[k] !== "" && f[k] !== false);
}

export function filterCases(cases: CaseSummary[], f: RadarFilters, now: number): CaseSummary[] {
  const q = f.query?.toLowerCase();
  return cases.filter(
    (c) =>
      (!f.priority || c.priority === f.priority) &&
      (!f.team || c.owner.team.toLowerCase().includes(f.team.toLowerCase())) &&
      (!f.owner || (c.owner.person ?? "").toLowerCase().includes(f.owner.toLowerCase())) &&
      (!f.overdue || (c.due_at !== null && c.due_at !== undefined && Date.parse(c.due_at) < now)) &&
      (!q || `${c.title} ${c.next_step ?? ""}`.toLowerCase().includes(q)),
  );
}

export function filterLabel(f: RadarFilters): string {
  const parts = FILTER_KEYS.flatMap((k) => (f[k] && f[k] !== true ? [`${k} ${f[k]}`] : f[k] === true ? [k] : []));
  return parts.length ? parts.join(", ") : "all open cases";
}

export const TOOL_PRESENT: Record<string, string> = {
  list_cases: "Checking open cases",
  get_case: "Reading the case",
  who_is_on_call: "Checking who is on call",
  search_kb: "Searching the knowledge base",
  remember: "Making a note",
};

const SELECTORS: Record<string, (a: UiAction) => string[]> = {
  card: (a) => [`[data-case-card="${a.case_id}"]`],
  steps: (a) => (a.ref ? [`[data-hl="steps"][data-hl-ref="${CSS.escape(a.ref)}"]`] : []).concat(`[data-hl="steps"]`),
  evidence: (a) => (a.ref ? [`[data-hl="evidence"][data-hl-ref="${CSS.escape(a.ref)}"]`] : []).concat(`[data-hl="evidence"]`),
  owner: () => [`[data-hl="owner"]`],
  guest_line: () => [`[data-hl="guest_line"]`],
};

function find(a: UiAction): HTMLElement | null {
  for (const sel of SELECTORS[a.target ?? "card"]?.(a) ?? []) {
    const el = document.querySelector<HTMLElement>(sel);
    if (el) return el;
  }
  return null;
}

export function lookLabel(a: UiAction): string {
  const c = a.case_id ? ` ${a.case_id}` : "";
  if (a.type === "filter_radar") return `Radar, ${filterLabel(filtersFromAction(a))}`;
  if (a.type === "open_case" || a.type === "focus_case") return `Case${c}`;
  const part = { card: "Card", steps: "Next step", evidence: "Evidence", owner: "Owner", guest_line: "Guest line" }[a.target ?? "card"];
  return `${part}${c}`;
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// Waits for navigation to render the target, then scrolls and pulses it.
export async function pointAt(a: UiAction, waitMs = 2500): Promise<boolean> {
  const deadline = Date.now() + waitMs;
  let el = find(a);
  while (!el && Date.now() < deadline) {
    await sleep(120);
    el = find(a);
  }
  if (!el) return false;
  el.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  el.classList.remove("agent-look");
  void el.offsetWidth;
  el.classList.add("agent-look");
  setTimeout(() => el.classList.remove("agent-look"), 3200);
  return true;
}

export const MARKER = /\[(\d+(?:\s*,\s*\d+)*)\]/g;

export function userIsTyping(): boolean {
  const el = document.activeElement;
  if (!(el instanceof HTMLElement)) return false;
  const field = el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT";
  return field && !el.closest("[data-assistant]");
}
