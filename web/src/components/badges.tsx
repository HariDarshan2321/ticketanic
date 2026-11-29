import type { CaseSummary } from "@/lib/api";
import { berlinTime } from "@/lib/format";
import { ownerName } from "@/lib/owner";

const PRIORITY_CLASS: Record<CaseSummary["priority"], string> = {
  urgent: "bg-urgent-soft text-urgent",
  high: "bg-high-soft text-high",
  medium: "bg-medium-soft text-medium",
  low: "bg-low-soft text-low",
};

const pill = "inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[0.6875rem] leading-none tracking-wide uppercase";

export function PriorityBadge({ priority }: { priority: CaseSummary["priority"] }) {
  return (
    <span className={`${pill} ${PRIORITY_CLASS[priority]}`}>
      <span aria-hidden className="size-1.5 rounded-full bg-current" />
      {priority}
    </span>
  );
}

export function OwnerChip({ owner }: { owner: CaseSummary["owner"] }) {
  const name = ownerName(owner);
  return (
    <span className="inline-flex items-center gap-2 text-sm">
      <span aria-hidden className="grid size-6 place-items-center rounded-full bg-brand font-mono text-[0.625rem] text-brand-ink uppercase">
        {initials(name)}
      </span>
      {name}
    </span>
  );
}

export function ScopeTag({ scope }: { scope: CaseSummary["scope"] }) {
  const label = { reservation: "Stay", unit: "Flat", building: "Building" }[scope];
  return <span className={`${pill} bg-bg text-muted ring-1 ring-line ring-inset`}>{label}</span>;
}

export function DueBadge({ at, label = "Due" }: { at: string | null | undefined; label?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-mono text-xs text-muted tabular-nums">
      <span>{label}</span>
      <time dateTime={at ?? undefined} className="text-ink">
        {berlinTime(at)}
      </time>
    </span>
  );
}

function initials(name: string) {
  return name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0])
    .join("");
}
