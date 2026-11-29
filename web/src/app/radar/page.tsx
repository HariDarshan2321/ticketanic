import { ApiError } from "@/components/ApiError";
import { NightBriefButton } from "@/components/NightBriefButton";
import { AssistantPanel } from "@/components/AssistantPanel";
import { RadarLive } from "@/components/RadarLive";
import { PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import { berlinTime } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function RadarPage() {
  let radar;
  try {
    radar = await unwrap(serverApi.GET("/radar"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <>
      <PageHeader eyebrow="Operations" title="Radar" meta={berlinTime(radar.t)}>
        Every open problem, with an owner and a next step. Fix it before the guest notices.
      </PageHeader>
      <NightBriefButton />
      <RadarLive initial={radar} />
      <AssistantPanel />
    </>
  );
}
