"use client";

import { useEffect, useState } from "react";

import { browserApi } from "@/lib/api";
import type { MemoryItem } from "@/lib/assistant";

export function MemoryDrawer({ onClose }: { onClose: () => void; floating?: boolean }) {
  const [items, setItems] = useState<MemoryItem[] | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    void browserApi.GET("/ops/memory").then(({ data }) => (data ? setItems(data.items) : setError(true)));
  }, []);

  async function forget(id: number) {
    const { data } = await browserApi.POST("/ops/memory/{item_id}/forget", { params: { path: { item_id: id } } });
    if (data) setItems(data.items);
  }

  return (
    <aside
      role="dialog"
      aria-label="What Tic remembers"
      className="absolute inset-x-0 bottom-0 z-10 max-h-[70%] overflow-y-auto border-t border-line bg-bg p-5 shadow-2xl"
    >
      <div className="flex items-center">
        <h3 className="font-display text-base font-medium">What I remember</h3>
        <button type="button" onClick={onClose} className="btn btn-ghost btn-sm ml-auto">
          Close
        </button>
      </div>
      {error && <p className="mt-3 text-sm text-urgent">Could not load memory.</p>}
      {items?.length === 0 && <p className="mt-3 text-sm text-muted">Nothing yet. Tell me a preference and I will keep it.</p>}
      <ul className="mt-3 space-y-2">
        {items?.map((m) => (
          <li key={m.id} className="flex items-start gap-3 rounded-lg bg-surface p-3 text-sm">
            <span className="eyebrow mt-0.5 shrink-0">{m.kind}</span>
            <span className="flex-1">{m.text}</span>
            <button type="button" onClick={() => void forget(m.id)} className="btn btn-ghost btn-sm shrink-0">
              Forget<span className="sr-only"> this</span>
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}
