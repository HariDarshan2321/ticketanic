import Link from "next/link";

import { ApiError } from "@/components/ApiError";
import { OwnerChip, PriorityBadge, ScopeTag } from "@/components/badges";
import { CaseActions } from "@/components/CaseActions";
import { EvidenceChip } from "@/components/EvidenceChip";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import { berlinTime } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function CasePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let item;
  try {
    item = await unwrap(serverApi.GET("/cases/{case_id}", { params: { path: { case_id: id } } }));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <div className="space-y-6">
      <Link href="/radar" className="text-sm text-accent">
        ← Radar
      </Link>
      <div className="flex items-center gap-3">
        <PriorityBadge priority={item.priority} />
        <ScopeTag scope={item.scope} />
        <span className="text-sm text-slate-500">due {berlinTime(item.due_at)}</span>
      </div>
      <h1 className="text-2xl font-bold">{item.title}</h1>

      <section className="rounded-lg border-2 border-accent bg-white p-4 dark:bg-slate-900">
        <div className="text-xs uppercase tracking-wide text-slate-500">Next step</div>
        <p className="mt-1 text-lg font-semibold">{item.next_step}</p>
        <div className="mt-3 flex items-center gap-2">
          <OwnerChip owner={item.owner} />
          {item.escalate_at && <span className="text-xs text-slate-500">escalates {berlinTime(item.escalate_at)}</span>}
        </div>
      </section>

      <section>
        <div className="text-xs uppercase tracking-wide text-slate-500">Guest line</div>
        <p className="mt-1">{item.guest_line ?? "Guest is not told (fix before they notice)."}</p>
      </section>

      <CaseActions caseId={item.case_id} />

      <section className="space-y-2">
        <h2 className="font-semibold">Evidence</h2>
        <div className="flex flex-wrap gap-2">
          {item.evidence.map((e) => (
            <EvidenceChip key={`${e.source_file}/${e.source_id}`} evidence={e} />
          ))}
        </div>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold">Steps</h2>
        <ol className="space-y-1">
          {item.steps.map((s) => (
            <li key={s.id} className="flex gap-2 text-sm">
              <span className="w-16 font-mono text-xs uppercase text-slate-500">{s.state}</span>
              <span>{s.text}</span>
              {s.owner && <span className="text-slate-500">· {s.owner}</span>}
            </li>
          ))}
        </ol>
      </section>

      <section className="space-y-2">
        <h2 className="font-semibold">Timeline</h2>
        <ul className="space-y-1 text-sm">
          {item.history.map((h) => (
            <li key={h.seq} className="flex gap-3">
              <span className="font-mono text-slate-500">{berlinTime(h.ts)}</span>
              <span className="font-semibold">{h.type}</span>
              <span className="text-slate-500">{h.actor}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
