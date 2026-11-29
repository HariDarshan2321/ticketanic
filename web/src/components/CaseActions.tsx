"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { browserApi } from "@/lib/api";
import { dispatchedTo } from "@/lib/caseView";
import { ownerName } from "@/lib/owner";

const POLL_MS = 3000;
const POLL_FOR_MS = 2 * 60 * 1000;

export function CaseActions({
  caseId,
  finished = false,
  fixReported = false,
}: {
  caseId: string;
  finished?: boolean;
  fixReported?: boolean;
}) {
  const router = useRouter();
  const [status, setStatus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [guestInformed, setGuestInformed] = useState(false);
  const [pendingUntil, setPendingUntil] = useState<number | null>(null);
  const path = { params: { path: { case_id: caseId } } };

  // While a dispatch waits for the WhatsApp reply, re-render the server page so owner and steps update.
  useEffect(() => {
    if (pendingUntil === null) return;
    const id = setInterval(() => {
      if (Date.now() > pendingUntil) setPendingUntil(null);
      else router.refresh();
    }, POLL_MS);
    return () => clearInterval(id);
  }, [pendingUntil, router]);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    try {
      setStatus(await action());
      router.refresh();
    } finally {
      setBusy(false);
    }
  }

  async function dispatch() {
    const { data, error } = await browserApi.POST("/cases/{case_id}/dispatch", { ...path, body: {} });
    if (!data) return String(error);
    setPendingUntil(Date.now() + POLL_FOR_MS);
    return `Sent to ${dispatchedTo(data.case.history, data.case.owner)}${data.mocked ? " (mock)" : ""}. Waiting for the reply…`;
  }
  async function escalate() {
    const { data } = await browserApi.POST("/cases/{case_id}/escalate", { ...path, body: { reason: "does not answer" } });
    return data ? `Escalated to ${ownerName(data.owner)}` : "Escalation failed";
  }
  async function close() {
    setPendingUntil(null);
    const { data } = await browserApi.POST("/cases/{case_id}/close", { ...path, body: { reason: "fixed", close_as: "prevented" } });
    return data ? `Closed as ${data.status}` : "Close failed";
  }

  async function verify() {
    const { data } = await browserApi.POST("/cases/{case_id}/verify", { ...path, body: { guest_informed: guestInformed } });
    return data ? `Verified, case ${data.status}` : "Verify failed";
  }

  if (finished) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      <button onClick={() => run(dispatch)} disabled={busy} className="btn btn-primary">
        Dispatch <span aria-hidden>↗</span>
      </button>
      {fixReported && (
        <>
          <button onClick={() => run(verify)} disabled={busy} className="btn btn-primary">
            Verify fix
          </button>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={guestInformed} onChange={(e) => setGuestInformed(e.target.checked)} />
            Guest informed
          </label>
        </>
      )}
      <button onClick={() => run(escalate)} disabled={busy} className="btn btn-secondary">
        Does not answer
      </button>
      <button onClick={() => run(close)} disabled={busy} className="btn btn-ghost">
        Close
      </button>
      <span role="status" className="text-sm text-muted">
        {busy ? "Sending…" : status}
      </span>
      {pendingUntil !== null && <span aria-hidden className="size-2 animate-pulse rounded-full bg-ok" />}
    </div>
  );
}
