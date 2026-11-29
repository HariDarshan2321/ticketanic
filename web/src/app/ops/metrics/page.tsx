import { ApiError } from "@/components/ApiError";
import { MetricsView } from "@/components/MetricsView";
import { PageHeader } from "@/components/ui";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

export default async function MetricsPage() {
  let metrics;
  try {
    metrics = await unwrap(serverApi.GET("/ops/metrics"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return (
    <>
      <PageHeader eyebrow="Ops" title="Metrics">
        How fast cases get an owner and a fix, and what ClickHouse holds right now.
      </PageHeader>
      <MetricsView metrics={metrics} />
    </>
  );
}
