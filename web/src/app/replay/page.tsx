import { ApiError } from "@/components/ApiError";
import { ReplayPanel } from "@/components/ReplayPanel";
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
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Replay</h1>
      <p className="text-sm text-slate-500">Events that start with “If” only happen when someone acts. Fire them by hand.</p>
      <ReplayPanel initial={state} />
    </div>
  );
}
