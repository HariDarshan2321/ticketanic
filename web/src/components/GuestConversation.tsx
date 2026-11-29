import type { Schemas } from "@/lib/api";
import { berlinTime } from "@/lib/format";

import { SectionTitle } from "./ui";

type Talk = { channel: string; label?: string; from: "guest" | "agent"; text: string };

export function GuestConversation({ history }: { history: Schemas["CaseEvent"][] }) {
  const talk = history.flatMap((h) => {
    const t = h.data.guest_talk as Talk | undefined;
    return h.type === "evidence_added" && t ? [{ key: h.seq, at: h.ts, ...t }] : [];
  });
  if (talk.length === 0) return null;
  return (
    <section>
      <SectionTitle title="Guest messages" count={talk.length} hint={`via ${talk[0]?.label ?? talk[0]?.channel}`} />
      <ol className="space-y-3" aria-label="Guest messages">
        {talk.map((m) => (
          <li key={m.key} className={`flex ${m.from === "agent" ? "justify-start" : "justify-end"}`}>
            <div
              className={`max-w-[92%] rounded-card p-4 sm:max-w-[80%] ${m.from === "agent" ? "bg-surface" : "bg-brand text-brand-ink"}`}
            >
              <div className="flex flex-wrap items-center gap-x-2 font-mono text-xs">
                <span>{m.from === "agent" ? "Ticketanic agent" : "Guest"}</span>
                <span className="opacity-70">{berlinTime(m.at)}</span>
                <span className="rounded-full bg-ink px-2 py-0.5 text-[0.6875rem] text-ink-inverse">
                  {m.label ?? m.channel}
                </span>
              </div>
              <p className="mt-2 text-[0.9375rem] whitespace-pre-line">{m.text}</p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
