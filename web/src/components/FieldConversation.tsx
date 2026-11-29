import type { Schemas } from "@/lib/api";
import { berlinTime } from "@/lib/format";

import { EmptyState, SectionTitle } from "./ui";

type Said = { kind: "reply" | "voice"; person?: string | null; text: string };
type Message = { key: number; at: string; out: boolean; who: string; kind: "task" | "reply" | "voice"; text: string };

function toMessages(history: Schemas["CaseEvent"][]): Message[] {
  const messages: Message[] = [];
  for (const h of history) {
    if (h.type === "dispatched" && typeof h.data.text === "string") {
      const to = typeof h.data.to === "string" ? h.data.to : "Field";
      messages.push({ key: h.seq, at: h.ts, out: true, who: `Ticketanic to ${to}`, kind: "task", text: h.data.text });
    }
    const said = h.data.field as Said | undefined;
    if (h.type === "evidence_added" && said) {
      messages.push({ key: h.seq, at: h.ts, out: false, who: said.person ?? h.actor, kind: said.kind, text: said.text });
    }
  }
  return messages;
}

export function FieldConversation({ history }: { history: Schemas["CaseEvent"][] }) {
  const messages = toMessages(history);
  return (
    <section>
      <SectionTitle title="Field conversation" count={messages.length} hint="WhatsApp, door codes hidden" />
      {messages.length === 0 ? (
        <EmptyState title="No messages yet">Dispatch the step to send the task on WhatsApp.</EmptyState>
      ) : (
        <ol className="space-y-3" aria-label="Field conversation">
          {messages.map((m) => (
            <li key={m.key} className={`flex ${m.out ? "justify-start" : "justify-end"}`}>
              <div
                className={`max-w-[92%] rounded-card p-4 sm:max-w-[80%] ${m.out ? "bg-surface" : "bg-brand text-brand-ink"}`}
              >
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 font-mono text-xs">
                  <span>{m.who}</span>
                  <span className="opacity-70">{berlinTime(m.at)}</span>
                  {m.kind === "voice" && (
                    <span className="rounded-full bg-ink px-2 py-0.5 text-[0.6875rem] text-ink-inverse uppercase">
                      Voice note
                    </span>
                  )}
                </div>
                <p className="mt-2 text-[0.9375rem] whitespace-pre-line">
                  {m.kind === "voice" ? <span className="italic">&ldquo;{m.text}&rdquo;</span> : m.text}
                </p>
                {m.kind === "voice" && <p className="mt-1 font-mono text-[0.6875rem] opacity-70">Transcript</p>}
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
