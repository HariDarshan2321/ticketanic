import { ApiError } from "@/components/ApiError";
import { ApproveButtons } from "@/components/ApproveButtons";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function KnowledgePage() {
  let fixes, cards;
  try {
    [fixes, cards] = await Promise.all([
      unwrap(serverApi.GET("/kb", { params: { query: { status: "pending" } } })),
      unwrap(serverApi.GET("/cards")),
    ]);
  } catch (error) {
    return <ApiError error={error} />;
  }
  const box = "rounded border border-slate-200 bg-white p-3 text-sm whitespace-pre-wrap dark:border-slate-800 dark:bg-slate-900";
  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">Knowledge &amp; cards</h1>
      <section className="space-y-4">
        <h2 className="font-semibold">Pending knowledge fixes · {fixes.length}</h2>
        {fixes.map((fix) => (
          <article key={fix.entry_id} className="space-y-2">
            <h3 className="font-semibold">{fix.current.title}</h3>
            <p className="text-sm text-slate-500">{fix.reason}</p>
            <div className="grid gap-3 md:grid-cols-2">
              <div className={`${box} line-through decoration-urgent/40`}>{fix.current.body}</div>
              <div className={`${box} border-accent`}>{fix.proposed.body}</div>
            </div>
            <ApproveButtons kind="kb" id={fix.entry_id} />
          </article>
        ))}
      </section>
      <section className="space-y-4">
        <h2 className="font-semibold">Playbook cards · {cards.length}</h2>
        {cards.map((card) => (
          <article key={card.card_id} className="space-y-2">
            <div className="flex items-center gap-2">
              <h3 className="font-mono font-semibold">{card.card_id}</h3>
              <span className="text-xs uppercase text-slate-500">{card.status} · v{card.version}</span>
            </div>
            <p className="text-sm">{card.summary}</p>
            <pre className={`${box} font-mono text-xs`}>{card.yaml}</pre>
            {card.status !== "approved" && <ApproveButtons kind="card" id={card.card_id} />}
          </article>
        ))}
      </section>
    </div>
  );
}
