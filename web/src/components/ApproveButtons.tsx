"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";

// TODO(W6): Edit opens an editor.
export function ApproveButtons({ kind, id }: { kind: "kb" | "card"; id: string }) {
  const [result, setResult] = useState<string | null>(null);

  async function decide(action: "approve" | "reject") {
    const me = await browserApi.GET("/auth/me");
    if (!me.data) return;
    // The API takes the approver from the session; this field only satisfies the contract.
    const body = { action, approver: me.data.name };
    const res =
      kind === "kb"
        ? await browserApi.POST("/kb/{entry_id}/approve", { params: { path: { entry_id: id } }, body })
        : await browserApi.POST("/cards/{card_id}/approve", { params: { path: { card_id: id } }, body });
    setResult(res.data ? `${res.data.status} by ${res.data.approved_by}` : "failed");
  }

  if (result) return <span className="text-sm text-muted" role="status">{result}</span>;
  return (
    <div className="flex gap-2">
      <button onClick={() => decide("approve")} className="btn btn-primary btn-sm">
        Approve
      </button>
      <button onClick={() => decide("reject")} className="btn btn-ghost btn-sm">
        Reject
      </button>
    </div>
  );
}
