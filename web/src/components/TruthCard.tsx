import type { TruthMeter } from "@/lib/api";

const na = (v: number | null | undefined) => (v === null || v === undefined ? "n/a" : String(v));

export function TruthCard({ meter }: { meter: TruthMeter }) {
  const wrong = meter.rows.filter((r) => r.arbio_wrong);
  return (
    <section className="card space-y-3">
      <div className="eyebrow">Bot truth meter · unread chats</div>
      <p className="font-display text-lg font-medium">
        Arbio auto-reply: wrong in {meter.arbio_wrong} of {meter.chats} · Ticketanic: wrong in{" "}
        {na(meter.ticketanic_wrong)} of {meter.chats}
      </p>
      <p className="text-sm text-muted">
        Ticketanic graded on {meter.ticketanic_graded} of {meter.chats} chats from recorded evals; the rest are n/a.
        Correct after an approved knowledge fix: {na(meter.flipped_after_kb_fix)}.
      </p>
      <ul className="space-y-2 text-sm">
        {wrong.map((r) => (
          <li key={r.conversation_id}>
            <span className="font-medium">{r.guest}:</span> <q className="text-muted">{r.auto_reply}</q>
            {r.contradiction && (
              <span className="ml-1 font-mono text-xs">
                ✕ {r.contradiction.label} ({r.contradiction.source_file} {r.contradiction.source_id})
              </span>
            )}
            <span className="ml-1 font-mono text-xs text-muted">
              Ticketanic: {r.ticketanic_wrong === null ? "n/a" : r.ticketanic_wrong ? "wrong" : "correct"}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
