import Link from "next/link";

import type { CaseSummary } from "@/lib/api";

import { urgency } from "@/lib/radarView";

import { DueBadge, OwnerChip, PriorityBadge, ScopeTag } from "./badges";

function Countdown({ due, now }: { due: number; now: number }) {
  const mins = Math.round(Math.abs(due - now) / 60000);
  const text = mins >= 60 ? `${Math.floor(mins / 60)}h ${mins % 60}m` : `${mins}m`;
  const late = due < now;
  return (
    <span className={`ml-2 font-mono text-xs tabular-nums ${late ? "text-urgent" : "text-ink"}`}>
      {late ? `${text} late` : `in ${text}`}
    </span>
  );
}

export function CaseCard({ item, now, variant }: { item: CaseSummary; now?: number; variant?: "radar" }) {
  const radar = variant === "radar";
  return (
    <Link
      href={`/cases/${item.case_id}`}
      data-case-card={item.case_id}
      className={`group card block rounded-card transition-shadow duration-150 hover:shadow-[inset_0_0_0_9999px_var(--hover)] ${radar ? "p-4 sm:p-5 lg:p-6" : ""} ${
        now === undefined ? "" : { late: "border-l-4 border-urgent", soon: "border-l-4 border-high", ok: "" }[urgency(item, now)]
      }`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <PriorityBadge priority={item.priority} />
        <ScopeTag scope={item.scope} />
        <span className="ml-auto">
          <DueBadge at={item.due_at} />
          {now !== undefined && item.due_at && <Countdown due={Date.parse(item.due_at)} now={now} />}
        </span>
      </div>
      <h3 className={`mt-4 font-display leading-snug ${radar ? "text-lg font-semibold [overflow-wrap:anywhere] lg:text-xl" : "text-lg font-medium"}`}>
        {item.title}
        <span aria-hidden className="ml-1 inline-block text-muted transition-transform group-hover:translate-x-0.5">
          →
        </span>
      </h3>
      {item.next_step && (
        <p className={radar ? "radar-next-action mt-3 rounded-xl px-3 py-2.5 text-sm leading-snug [overflow-wrap:anywhere]" : "mt-1.5 text-sm text-muted"}>
          {radar && <><strong className="mr-1 font-semibold">Next action</strong>{" "}</>}
          {item.next_step}
        </p>
      )}
      <div className={`mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 ${radar ? "" : "border-t border-line pt-3"}`}>
        <OwnerChip owner={item.owner} />
        {item.city && <span className="ml-auto font-mono text-xs text-muted uppercase">{item.city}</span>}
      </div>
    </Link>
  );
}
