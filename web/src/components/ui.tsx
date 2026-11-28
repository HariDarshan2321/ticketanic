import type { ReactNode } from "react";

export function PageHeader({
  eyebrow,
  title,
  meta,
  children,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  meta?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="mb-8 space-y-3">
      {eyebrow && <div className="eyebrow">{eyebrow}</div>}
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h1 className="font-display text-3xl font-medium sm:text-4xl">{title}</h1>
        {meta && <span className="font-mono text-sm text-muted">{meta}</span>}
      </div>
      {children && <div className="max-w-2xl text-muted">{children}</div>}
    </header>
  );
}

export function SectionTitle({ title, count, hint }: { title: string; count?: number; hint?: string }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <h2 className="font-display text-lg font-medium">{title}</h2>
      {count !== undefined && (
        <span className="rounded-full bg-surface-strong px-2 py-0.5 font-mono text-xs tabular-nums">{count}</span>
      )}
      {hint && <span className="text-sm text-muted">{hint}</span>}
    </div>
  );
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="rounded-card border border-dashed border-line px-5 py-8 text-center">
      <p className="font-display font-medium">{title}</p>
      {children && <p className="mt-1 text-sm text-muted">{children}</p>}
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={`animate-pulse rounded-card bg-surface ${className}`} />;
}
