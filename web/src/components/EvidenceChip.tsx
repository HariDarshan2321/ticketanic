"use client";

import { useState } from "react";

import { browserApi, type Evidence } from "@/lib/api";

export function EvidenceChip({ evidence }: { evidence: Evidence }) {
  const [record, setRecord] = useState<unknown>(null);

  async function open() {
    const { data } = await browserApi.GET("/sources/{file}/{source_id}", {
      params: { path: { file: evidence.source_file, source_id: evidence.source_id } },
    });
    setRecord(data?.record ?? { error: "source not found" });
  }

  return (
    <>
      <button
        onClick={open}
        className="rounded-full border border-slate-300 px-3 py-1 text-left text-xs hover:border-accent dark:border-slate-700"
        title={`${evidence.source_file} · ${evidence.source_id}`}
      >
        {evidence.label}
      </button>
      {record !== null && (
        <div className="fixed inset-y-0 right-0 z-10 w-full max-w-xl overflow-auto border-l border-slate-200 bg-white p-4 shadow-xl dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-2 flex items-center">
            <span className="font-mono text-xs text-slate-500">
              {evidence.source_file} / {evidence.source_id}
            </span>
            <button onClick={() => setRecord(null)} className="ml-auto text-sm text-accent">
              Close
            </button>
          </div>
          <pre className="whitespace-pre-wrap text-xs">{JSON.stringify(record, null, 2)}</pre>
        </div>
      )}
    </>
  );
}
