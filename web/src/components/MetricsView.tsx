import type { ClickHouseQuery, OpsMetrics } from "@/lib/api";
import { EmptyState, SectionTitle } from "@/components/ui";

const minutes = (value: number | null | undefined) => (value == null ? "–" : `${value} min`);

function Tile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card">
      <div className="eyebrow">{label}</div>
      <div className="mt-2 font-display text-3xl font-medium tabular-nums">{value}</div>
    </div>
  );
}

function QueryCard({ query }: { query: ClickHouseQuery }) {
  return (
    <article className="card space-y-3">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h3 className="font-display text-base font-medium">{query.label}</h3>
        <span className="font-mono text-xs text-muted tabular-nums">
          {query.rows} rows · {query.elapsed_ms == null ? "–" : `${query.elapsed_ms} ms`}
          {query.read_rows != null && ` · ${query.read_rows} scanned`}
        </span>
      </div>
      <pre className="overflow-x-auto rounded-xl bg-bg p-3 font-mono text-xs whitespace-pre">{query.sql}</pre>
      <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 font-mono text-xs">
        {query.result.map((row, i) => (
          <div key={i} className="contents">
            <dt className="truncate">{row[0]}</dt>
            <dd className="text-right tabular-nums">{row.slice(1).join(" · ")}</dd>
          </div>
        ))}
      </dl>
    </article>
  );
}

export function MetricsView({ metrics }: { metrics: OpsMetrics }) {
  const { cases, clickhouse } = metrics;
  return (
    <div className="space-y-12">
      <section>
        <SectionTitle title="Case flow" hint="In this replay" />
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Tile label="Open" value={cases.open} />
          <Tile label="Closed" value={cases.closed} />
          <Tile label="Prevented" value={cases.prevented} />
          <Tile label="Guest told" value={cases.guest_told} />
          <Tile label="Signal to owner" value={minutes(cases.median_minutes_to_owner)} />
          <Tile label="Signal to fixed" value={minutes(cases.median_minutes_to_fixed)} />
          <Tile
            label="Fixed same day"
            value={
              cases.fixed_same_day_pct === null
                ? "–"
                : `${cases.fixed_same_day} (${cases.fixed_same_day_pct}%)`
            }
          />
        </div>
        <p className="mt-2 font-mono text-xs text-muted">Medians, in replay time.</p>
        {cases.by_card.length > 0 && (
          <div className="card mt-3">
            <div className="eyebrow mb-2">Cases by card</div>
            <ul className="space-y-1 font-mono text-sm">
              {cases.by_card.map((row) => (
                <li key={row.card_id ?? "none"} className="flex justify-between gap-4">
                  <span className="truncate">{row.card_id ?? "no card"}</span>
                  <span className="tabular-nums">{row.cases}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
      <section>
        <SectionTitle title="ClickHouse" hint="Live read-only queries" />
        {clickhouse.status === "not_connected" ? (
          <EmptyState title="ClickHouse not connected">
            The case numbers above do not need it. Set the CLICKHOUSE settings to see live queries.
          </EmptyState>
        ) : (
          <div className="grid gap-3 lg:grid-cols-2">
            {(clickhouse.queries ?? []).map((q) => (
              <QueryCard key={q.label} query={q} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
