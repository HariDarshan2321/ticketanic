import { ApiError } from "@/components/ApiError";
import { ApproveButtons } from "@/components/ApproveButtons";
import { TruthCard } from "@/components/TruthCard";
import { EmptyState, PageHeader, SectionTitle } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function KnowledgePage() {
  let fixes, cards, truth;
  try {
    [fixes, cards, truth] = await Promise.all([
      unwrap(serverApi.GET("/kb", { params: { query: { status: "pending" } } })),
      unwrap(serverApi.GET("/cards")),
      unwrap(serverApi.GET("/metrics/truth")),
    ]);
  } catch (error) {
    return <ApiError error={error} />;
  }
  const box = "rounded-xl p-4 text-sm whitespace-pre-wrap";
  return (
    <>
      <PageHeader eyebrow="Learning" title="Knowledge & cards">
        Fixes and playbooks learned from closed cases. Nothing goes live without a named approver.
      </PageHeader>
      <div className="space-y-12">
        <TruthCard meter={truth} />
        <section>
          <SectionTitle title="Pending knowledge fixes" count={fixes.length} />
          {fixes.length === 0 ? (
            <EmptyState title="Nothing to review">The knowledge base matches what the team sees on site.</EmptyState>
          ) : (
            <div className="space-y-4">
              {fixes.map((fix) => (
                <article key={fix.entry_id} className="card space-y-4">
                  <div>
                    <h3 className="font-display text-lg font-medium">{fix.current.title}</h3>
                    <p className="mt-1 text-sm text-muted">{fix.reason}</p>
                  </div>
                  <div className="grid gap-3 md:grid-cols-2">
                    <div>
                      <div className="eyebrow mb-2">Today</div>
                      <div className={`${box} bg-bg text-muted line-through decoration-urgent/50`}>{fix.current.body}</div>
                    </div>
                    <div>
                      <div className="eyebrow mb-2">Proposed</div>
                      <div className={`${box} bg-bg ring-2 ring-brand`}>{fix.proposed.body}</div>
                    </div>
                  </div>
                  <ApproveButtons kind="kb" id={fix.entry_id} />
                </article>
              ))}
            </div>
          )}
        </section>
        <section>
          <SectionTitle title="Playbook cards" count={cards.length} />
          {cards.length === 0 ? (
            <EmptyState title="No playbook cards yet">Cards appear after a case closes.</EmptyState>
          ) : (
            <div className="space-y-4">
              {cards.map((card) => (
                <article key={card.card_id} className="card space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="font-mono text-sm font-medium">{card.card_id}</h3>
                    <span
                      className={`rounded-full px-2.5 py-1 font-mono text-[0.6875rem] leading-none uppercase ${
                        card.status === "approved" ? "bg-ok/15 text-ok" : "bg-medium-soft text-medium"
                      }`}
                    >
                      {card.status}
                    </span>
                    <span className="font-mono text-xs text-muted">v{card.version}</span>
                  </div>
                  <p>{card.summary}</p>
                  <details className="group">
                    <summary className="eyebrow cursor-pointer hover:text-ink">Show YAML</summary>
                    <pre className={`${box} mt-2 overflow-x-auto bg-bg font-mono text-xs`}>{card.yaml}</pre>
                  </details>
                  {card.status !== "approved" && <ApproveButtons kind="card" id={card.card_id} />}
                </article>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
