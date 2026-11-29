import Link from "next/link";

import { ApiError } from "@/components/ApiError";
import { DueBadge, OwnerChip, PriorityBadge, ScopeTag } from "@/components/badges";
import { CaseActions } from "@/components/CaseActions";
import { EvidenceChip } from "@/components/EvidenceChip";
import { FieldConversation } from "@/components/FieldConversation";
import { GuestConversation } from "@/components/GuestConversation";
import { GuestLinkQr } from "@/components/GuestLinkQr";
import { EmptyState, SectionTitle } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import { finishedBanner, fixReportedTitle } from "@/lib/caseView";
import { berlinTime } from "@/lib/format";

export const dynamic = "force-dynamic";

const STEP_CLASS = {
  todo: "bg-surface-strong text-ink",
  sent: "bg-medium-soft text-medium",
  accepted: "bg-brand text-brand-ink",
  done: "bg-ok/15 text-ok",
} as const;

export default async function CasePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  let item;
  try {
    item = await unwrap(serverApi.GET("/cases/{case_id}", { params: { path: { case_id: id } } }));
  } catch (error) {
    return <ApiError error={error} />;
  }
  const banner = finishedBanner(item.status, item.history);
  const reported = item.status === "open" ? fixReportedTitle(item.fix_reported_by) : null;
  const reservationId =item.scope === "reservation" ? item.scope_ids[0] : undefined;
  return (
    <div className="space-y-10">
      <header className="space-y-4">
        <Link href="/radar" className="eyebrow inline-flex items-center gap-1 hover:text-ink">
          <span aria-hidden>←</span> Radar
        </Link>
        <div className="flex flex-wrap items-center gap-2">
          <PriorityBadge priority={item.priority} />
          <ScopeTag scope={item.scope} />
          <DueBadge at={item.due_at} />
        </div>
        <h1 className="max-w-3xl font-display text-3xl font-medium sm:text-4xl">{item.title}</h1>
      </header>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-10">
          <section className="rounded-card bg-brand p-5 text-brand-ink sm:p-6">
            <div className="flex flex-wrap items-baseline justify-between gap-2 font-mono text-xs tracking-wide uppercase">
              <span>{banner || reported ? "Status" : "Next step"}</span>
              {!banner && item.due_at && <span className="tabular-nums">Due {berlinTime(item.due_at)}</span>}
            </div>
            <p className="mt-2 font-display text-xl leading-snug font-medium sm:text-2xl">
              {banner ? banner.title : (reported ?? item.next_step ?? "No next step yet")}
            </p>
            {banner?.by && <p className="mt-1 font-mono text-xs">{banner.by}</p>}
            <div data-hl="owner" className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-brand-ink/15 pt-4">
              <OwnerChip owner={item.owner} />
              {item.escalate_at && (
                <span className="font-mono text-xs">Escalates {berlinTime(item.escalate_at)}</span>
              )}
            </div>
          </section>

          <CaseActions caseId={item.case_id} finished={banner !== null} fixReported={reported !== null} />

          <section>
            <SectionTitle title="Steps" count={item.steps.length} />
            {item.steps.length === 0 ? (
              <EmptyState title="No steps yet" />
            ) : (
              <ol className="divide-y divide-line rounded-card border border-line">
                {item.steps.map((s) => (
                  <li key={s.id} data-hl="steps" data-hl-ref={s.id} className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:gap-4">
                    <span
                      className={`w-fit shrink-0 rounded-full px-2.5 py-1 font-mono text-[0.6875rem] leading-none uppercase ${STEP_CLASS[s.state ?? "todo"]}`}
                    >
                      {s.state ?? "todo"}
                    </span>
                    <span className="flex-1">{s.text}</span>
                    {s.owner && <span className="text-sm text-muted">{s.owner}</span>}
                  </li>
                ))}
              </ol>
            )}
          </section>

          <FieldConversation history={item.history} />
          <GuestConversation history={item.history} />

          <section>
            <SectionTitle title="Evidence" count={item.evidence.length} hint="Open a source to see the raw record" />
            {item.evidence.length === 0 ? (
              <EmptyState title="No evidence attached" />
            ) : (
              <div className="flex flex-wrap gap-2">
                {item.evidence.map((e) => (
                  <span key={`${e.source_file}/${e.source_id}`} data-hl="evidence" data-hl-ref={`${e.source_file}/${e.source_id}`} className="rounded-full">
                    <EvidenceChip evidence={e} />
                  </span>
                ))}
              </div>
            )}
          </section>
        </div>

        <aside className="space-y-8">
          {reservationId && <GuestLinkQr reservationId={reservationId} />}
          <section data-hl="guest_line" className="card">
            <div className="eyebrow">What the guest hears</div>
            <p className="mt-2">{item.guest_line ?? "Nothing yet. Fix it before they notice."}</p>
          </section>

          {item.guest_message && (
            <section className="card">
              <div className="eyebrow">Guest wrote</div>
              <p className="mt-2">{item.guest_message.text}</p>
              {item.guest_message.translation && (
                <p className="mt-2 border-t border-line pt-2 text-sm">
                  <span className="eyebrow">Translated from {item.guest_message.language ?? "another language"}</span>
                  <br />
                  {item.guest_message.translation}
                </p>
              )}
            </section>
          )}

          <section>
            <SectionTitle title="Timeline" />
            {item.history.length === 0 ? (
              <EmptyState title="No events yet" />
            ) : (
              <ol className="relative space-y-4 border-l border-line pl-5">
                {item.history.map((h) => (
                  <li key={h.seq} className="relative">
                    <span aria-hidden className="absolute top-1.5 -left-[1.4rem] size-2 rounded-full bg-ink" />
                    <div className="font-medium capitalize">{h.type.replaceAll("_", " ")}</div>
                    <div className="font-mono text-xs text-muted">
                      {berlinTime(h.ts)} · {h.actor}
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </aside>
      </div>
    </div>
  );
}
