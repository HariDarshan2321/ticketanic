import type { CaseSummary } from "@/lib/api";

const PRIORITY_CLASS: Record<CaseSummary["priority"], string> = {
  urgent: "bg-urgent text-white",
  high: "bg-high text-white",
  medium: "bg-medium text-white",
  low: "bg-low text-white",
};

export function PriorityBadge({ priority }: { priority: CaseSummary["priority"] }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-semibold uppercase ${PRIORITY_CLASS[priority]}`}>
      {priority}
    </span>
  );
}

export function OwnerChip({ owner }: { owner: CaseSummary["owner"] }) {
  return (
    <span className="rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-medium text-accent">
      {owner.person ?? owner.team}
    </span>
  );
}

export function ScopeTag({ scope }: { scope: CaseSummary["scope"] }) {
  const label = { reservation: "Stay", unit: "Flat", building: "Building" }[scope];
  return <span className="text-xs uppercase tracking-wide text-slate-500">{label}</span>;
}
