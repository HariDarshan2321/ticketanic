import { redirect } from "next/navigation";

import { UnauthorizedError } from "@/lib/api";

export function ApiError({ error }: { error: unknown }) {
  if (error instanceof UnauthorizedError) redirect("/login");
  return (
    <div className="rounded border border-urgent/40 bg-red-50 p-4 text-sm text-urgent dark:bg-red-950/30">
      Could not reach the API. Start it with <code>make dev</code>.
      <pre className="mt-2 whitespace-pre-wrap text-xs opacity-70">{String(error)}</pre>
    </div>
  );
}
