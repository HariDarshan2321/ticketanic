import { ApiError } from "@/components/ApiError";
import { ReplayPanel } from "@/components/ReplayPanel";
import { PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function ReplayPage() {
  let state;
  try {
    state = await unwrap(serverApi.GET("/replay"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <>
      <PageHeader eyebrow="Demo" title="Replay">
        Play the weekend again. Events that start with “If” only happen when someone acts. Fire them by hand.
      </PageHeader>
      <ReplayPanel initial={state} />
    </>
  );
}
