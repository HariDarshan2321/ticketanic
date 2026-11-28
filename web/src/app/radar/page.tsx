import { ApiError } from "@/components/ApiError";
import { CaseCard } from "@/components/CaseCard";
import { type CaseSummary, unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";
import { berlinTime } from "@/lib/format";

export const dynamic = "force-dynamic";

// TODO(W3): poll /radar?t= every 2 s, city/building filters, live input drawer (W9).
export default async function RadarPage() {
  let radar;
  try {
    radar = await unwrap(serverApi.GET("/radar"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <div className="space-y-6">
      <div className="flex items-baseline gap-4">
        <h1 className="text-2xl font-bold">Radar</h1>
        <span className="font-mono text-slate-500">{berlinTime(radar.t)}</span>
      </div>
      <div className="grid gap-6 md:grid-cols-2">
        <Lane title="Above water" hint="A guest wrote" cases={radar.above} />
        <Lane title="Below water" hint="No guest has written yet" cases={radar.below} />
      </div>
    </div>
  );
}

function Lane({ title, hint, cases }: { title: string; hint: string; cases: CaseSummary[] }) {
  return (
    <section className="space-y-3">
      <h2 className="font-semibold">
        {title} <span className="text-sm font-normal text-slate-500">· {hint} · {cases.length}</span>
      </h2>
      {cases.map((item) => (
        <CaseCard key={item.case_id} item={item} />
      ))}
    </section>
  );
}
