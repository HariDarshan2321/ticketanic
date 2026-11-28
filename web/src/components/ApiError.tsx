import { redirect } from "next/navigation";

import { UnauthorizedError } from "@/lib/api";

export function ApiError({ error }: { error: unknown }) {
  if (error instanceof UnauthorizedError) redirect("/login");
  return (
    <div role="alert" className="rounded-card border border-urgent/30 bg-urgent-soft p-5">
      <p className="font-display text-lg font-medium text-urgent">Could not reach the API.</p>
      <p className="mt-1 text-sm">
        Check that it runs. Locally, start it with <code className="font-mono">make dev</code>.
      </p>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-muted">Details</summary>
        <pre className="mt-2 font-mono text-xs whitespace-pre-wrap text-muted">{String(error)}</pre>
      </details>
    </div>
  );
}
