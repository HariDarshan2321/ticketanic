"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";

const APPROVER = "Lena Hartmann";

// TODO(W6): Edit opens an editor; approver comes from the session (A5).
export function ApproveButtons({ kind, id }: { kind: "kb" | "card"; id: string }) {
  const [result, setResult] = useState<string | null>(null);

  async function decide(action: "approve" | "reject") {
    const body = { action, approver: APPROVER };
    const res =
      kind === "kb"
        ? await browserApi.POST("/kb/{entry_id}/approve", { params: { path: { entry_id: id } }, body })
        : await browserApi.POST("/cards/{card_id}/approve", { params: { path: { card_id: id } }, body });
    setResult(res.data ? `${res.data.status} by ${res.data.approved_by}` : "failed");
  }

  if (result) return <span className="text-sm text-slate-500">{result}</span>;
  return (
    <div className="flex gap-2">
      <button onClick={() => decide("approve")} className="rounded bg-accent px-3 py-1.5 text-sm font-semibold text-white">
        Approve
      </button>
      <button onClick={() => decide("reject")} className="rounded border border-slate-300 px-3 py-1.5 text-sm dark:border-slate-700">
        Reject
      </button>
    </div>
  );
}
