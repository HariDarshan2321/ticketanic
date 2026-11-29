import { berlinTime } from "@/lib/format";
import { ownerName } from "@/lib/owner";

type HistoryEvent = { type: string; ts: string; actor: string; data: Record<string, unknown> };

export function dispatchedTo(history: HistoryEvent[], owner: { team: string; person?: string | null }): string {
  const to = history.findLast((e) => e.type === "dispatched")?.data.to;
  return typeof to === "string" && to ? to : ownerName(owner);
}

export function fixReportedTitle(by: string | null | undefined): string | null {
  return by ? `Fix reported by ${by} — verify` : null;
}

export function finishedBanner(status: string, history: HistoryEvent[]): { title: string; by: string } | null {
  if (status === "open") return null;
  const closed = history.findLast((e) => e.type === "closed");
  return {
    title: status === "prevented" ? "Prevented — fixed before the guest noticed" : "Closed",
    by: closed ? `by ${closed.actor}, ${berlinTime(closed.ts)}` : "",
  };
}
