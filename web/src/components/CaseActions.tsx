"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";

// TODO(W4): reflect the owner change after the WhatsApp reply without reload.
export function CaseActions({ caseId }: { caseId: string }) {
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const path = { params: { path: { case_id: caseId } } };

  async function run(action: () => Promise<string>) {
    setBusy(true);
    try {
      setStatus(await action());
    } finally {
      setBusy(false);
    }
  }

  async function dispatch() {
    const { data, error } = await browserApi.POST("/cases/{case_id}/dispatch", { ...path, body: {} });
    return data ? `Sent to ${data.case.owner.person ?? data.case.owner.team}${data.mocked ? " (mock)" : ""}` : String(error);
  }
  async function escalate() {
    const { data } = await browserApi.POST("/cases/{case_id}/escalate", { ...path, body: { reason: "does not answer" } });
    return data ? `Escalated to ${data.owner.person ?? data.owner.team}` : "Escalation failed";
  }
  async function close() {
    const { data } = await browserApi.POST("/cases/{case_id}/close", { ...path, body: { reason: "fixed", close_as: "prevented" } });
    return data ? `Closed as ${data.status}` : "Close failed";
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button onClick={() => run(dispatch)} disabled={busy} className="btn btn-primary">
        Dispatch <span aria-hidden>↗</span>
      </button>
      <button onClick={() => run(escalate)} disabled={busy} className="btn btn-secondary">
        Does not answer
      </button>
      <button onClick={() => run(close)} disabled={busy} className="btn btn-ghost">
        Close
      </button>
      <span role="status" className="text-sm text-muted">
        {busy ? "Sending…" : status}
      </span>
    </div>
  );
}
