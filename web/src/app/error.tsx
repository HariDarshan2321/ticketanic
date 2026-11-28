"use client";

export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  return (
    <div role="alert" className="rounded-card border border-urgent/30 bg-urgent-soft p-5">
      <p className="font-display text-lg font-medium text-urgent">Something went wrong.</p>
      <pre className="mt-2 font-mono text-xs whitespace-pre-wrap text-muted">{String(error)}</pre>
      <button onClick={retry} className="btn btn-primary mt-4">
        Try again
      </button>
    </div>
  );
}
