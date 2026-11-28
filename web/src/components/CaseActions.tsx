"use client";

import { useState } from "react";

import { browserApi } from "@/lib/api";

// TODO(W4): reflect the owner change after the WhatsApp reply without reload.
export function CaseActions({ caseId }: { caseId: string }) {
  const [status, setStatus] = useState<string | null>(null);
  const path = { params: { path: { case_id: caseId } } };

  async function dispatch() {
    const { data, error } = await browserApi.POST("/cases/{case_id}/dispatch", { ...path, body: {} });
    setStatus(data ? `Sent to ${data.case.owner.person ?? data.case.owner.team}${data.mocked ? " (mock)" : ""}` : String(error));
  }
  async function escalate() {
    const { data } = await browserApi.POST("/cases/{case_id}/escalate", { ...path, body: { reason: "does not answer" } });
    setStatus(data ? `Escalated to ${data.owner.person ?? data.owner.team}` : "Escalation failed");
  }
  async function close() {
    const { data } = await browserApi.POST("/cases/{case_id}/close", { ...path, body: { reason: "fixed", close_as: "prevented" } });
    setStatus(data ? `Closed as ${data.status}` : "Close failed");
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <button onClick={dispatch} className="rounded bg-accent px-4 py-2 text-sm font-semibold text-white">
        Dispatch
      </button>
      <button onClick={escalate} className="rounded border border-slate-300 px-4 py-2 text-sm dark:border-slate-700">
        Does not answer
      </button>
      <button onClick={close} className="rounded border border-slate-300 px-4 py-2 text-sm dark:border-slate-700">
        Close
      </button>
      {status && <span className="text-sm text-slate-500">{status}</span>}
    </div>
  );
}
