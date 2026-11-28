"use client";

import { useEffect, useState } from "react";

import { browserApi, type Evidence } from "@/lib/api";

export function EvidenceChip({ evidence }: { evidence: Evidence }) {
  const [record, setRecord] = useState<unknown>(null);

  async function open() {
    const { data } = await browserApi.GET("/sources/{file}/{source_id}", {
      params: { path: { file: evidence.source_file, source_id: evidence.source_id } },
    });
    setRecord(data?.record ?? { error: "source not found" });
  }

  useEffect(() => {
    if (record === null) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setRecord(null);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [record]);

  if (evidence.source_file === "guest_photos") {
    return (
      <a
        href={`/api/guest-photos/${encodeURIComponent(evidence.source_id)}`}
        target="_blank"
        rel="noreferrer"
        className="rounded-full bg-surface px-3 py-1.5 text-sm underline"
      >
        {evidence.label}
      </a>
    );
  }

  return (
    <>
      <button
        onClick={open}
        className="rounded-full bg-surface px-3 py-1.5 text-left text-sm transition-shadow hover:shadow-[inset_0_0_0_9999px_var(--hover)]"
        title={`${evidence.source_file} · ${evidence.source_id}`}
      >
        {evidence.label}
      </button>
      {record !== null && (
        <div className="fixed inset-0 z-30 flex justify-end bg-black/30" onClick={() => setRecord(null)}>
          <div
            role="dialog"
            aria-modal="true"
            aria-label={evidence.label}
            onClick={(e) => e.stopPropagation()}
            className="h-full w-full max-w-xl overflow-auto bg-bg p-6 shadow-2xl"
          >
            <div className="mb-4 flex items-start gap-4">
              <div className="min-w-0">
                <div className="eyebrow break-all">
                  {evidence.source_file} / {evidence.source_id}
                </div>
                <h2 className="mt-1 font-display text-lg font-medium">{evidence.label}</h2>
              </div>
              <button onClick={() => setRecord(null)} className="btn btn-secondary btn-sm ml-auto" autoFocus>
                Close
              </button>
            </div>
            <pre className="rounded-card bg-surface p-4 font-mono text-xs whitespace-pre-wrap">
              {JSON.stringify(record, null, 2)}
            </pre>
          </div>
        </div>
      )}
    </>
  );
}
