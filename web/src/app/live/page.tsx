import Link from "next/link";

import { ApiError } from "@/components/ApiError";
import { EmptyState, PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function LiveIndexPage() {
  let radar;
  try {
    radar = await unwrap(serverApi.GET("/radar"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  const stays = [...radar.above, ...radar.below].filter((c) => c.scope === "reservation");
  return (
    <>
      <PageHeader eyebrow="Voice" title="Live call">
        Open the guest side on one screen and the staff side on another.
      </PageHeader>
      {stays.length === 0 && <EmptyState title="No open stays">Live calls start from a reservation case.</EmptyState>}
      <ul className="space-y-3">
        {stays.map((c) => {
          const rsv = c.scope_ids[0];
          return (
            <li key={c.case_id} className="card flex flex-wrap items-center gap-3">
              <span className="min-w-0 basis-full font-display font-medium sm:basis-auto sm:flex-1">{c.title}</span>
              <Link href={`/live/${rsv}/guest`} className="btn btn-secondary btn-sm">Guest side</Link>
              <Link href={`/live/${rsv}/staff`} className="btn btn-primary btn-sm">Staff side</Link>
            </li>
          );
        })}
      </ul>
    </>
  );
}
