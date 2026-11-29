import { Suspense } from "react";

import { ApiError } from "@/components/ApiError";
import { RadarLive } from "@/components/RadarLive";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import { berlinTime } from "@/lib/format";

import "./radar.css";

export const dynamic = "force-dynamic";

export default async function RadarPage() {
  let radar;
  try {
    radar = await unwrap(serverApi.GET("/radar"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <div id="radar-page">
      <header className="radar-heading space-y-2">
        <p className="eyebrow">Operations</p>
        <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
          <h1 className="font-display text-4xl leading-none font-semibold sm:text-5xl">Radar</h1>
          <span className="font-mono text-sm text-muted">{berlinTime(radar.t)}</span>
        </div>
        <p className="text-sm text-muted sm:text-base">Every open problem, with an owner and a next step.</p>
      </header>
      <Suspense>
        <RadarLive initial={radar} />
      </Suspense>
    </div>
  );
}
