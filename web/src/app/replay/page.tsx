import { ApiError } from "@/components/ApiError";
import { ReplayPanel } from "@/components/ReplayPanel";
import { PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function ReplayPage() {
  let state, radar;
  try {
    state = await unwrap(serverApi.GET("/replay"));
    radar = await unwrap(serverApi.GET("/radar", { params: { query: { t: state.t } } }));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <>
      <PageHeader eyebrow="Demo" title="Replay">
        Play the weekend again. Left: what really happened. Right: what Ticketanic saw at the same minute.
      </PageHeader>
      <ReplayPanel initial={state} initialRadar={radar} />
    </>
  );
}
