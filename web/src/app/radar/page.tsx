import { ApiError } from "@/components/ApiError";
import { CaseCard } from "@/components/CaseCard";
import { EmptyState, PageHeader, SectionTitle } from "@/components/ui";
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
    <>
      <PageHeader eyebrow="Operations" title="Radar" meta={berlinTime(radar.t)}>
        Every open problem, with an owner and a next step. Fix it before the guest notices.
      </PageHeader>
      <div className="grid gap-8 md:grid-cols-2">
        <Lane title="Above water" hint="A guest wrote" empty="No guest is waiting for an answer." cases={radar.above} />
        <Lane title="Below water" hint="No guest has written yet" empty="Nothing found in the data right now." cases={radar.below} />
      </div>
    </>
  );
}

function Lane({ title, hint, empty, cases }: { title: string; hint: string; empty: string; cases: CaseSummary[] }) {
  return (
    <section aria-label={title}>
      <SectionTitle title={title} count={cases.length} hint={hint} />
      {cases.length === 0 ? (
        <EmptyState title="All clear">{empty}</EmptyState>
      ) : (
        <ul className="space-y-3">
          {cases.map((item) => (
            <li key={item.case_id}>
              <CaseCard item={item} />
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
