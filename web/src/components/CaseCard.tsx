import Link from "next/link";

import type { CaseSummary } from "@/lib/api";
import { berlinTime } from "@/lib/format";

import { OwnerChip, PriorityBadge, ScopeTag } from "./badges";

export function CaseCard({ item }: { item: CaseSummary }) {
  return (
    <Link
      href={`/cases/${item.case_id}`}
      className="block rounded-lg border border-slate-200 bg-white p-4 shadow-sm transition hover:border-accent dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex items-center gap-2">
        <PriorityBadge priority={item.priority} />
        <ScopeTag scope={item.scope} />
        <span className="ml-auto text-xs text-slate-500">due {berlinTime(item.due_at)}</span>
      </div>
      <h3 className="mt-2 font-semibold">{item.title}</h3>
      {item.next_step && <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{item.next_step}</p>}
      <div className="mt-3 flex items-center gap-2">
        <OwnerChip owner={item.owner} />
        {item.city && <span className="text-xs text-slate-500">{item.city}</span>}
      </div>
    </Link>
  );
}
