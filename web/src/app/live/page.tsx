import Link from "next/link";

import { ApiError } from "@/components/ApiError";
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
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Live call</h1>
      <ul className="space-y-2">
        {stays.map((c) => {
          const rsv = c.scope_ids[0];
          return (
            <li key={c.case_id} className="flex items-center gap-4 rounded border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900">
              <span className="flex-1">{c.title}</span>
              <Link href={`/live/${rsv}/guest`} className="text-sm text-accent">Guest side</Link>
              <Link href={`/live/${rsv}/staff`} className="text-sm text-accent">Staff side</Link>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
