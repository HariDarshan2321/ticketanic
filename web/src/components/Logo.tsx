export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className="shrink-0">
      <path
        d="M6 5h20a2 2 0 0 1 2 2v5a4 4 0 0 0 0 8v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-5a4 4 0 0 0 0-8V7a2 2 0 0 1 2-2Z"
        fill="#ddf299"
        stroke="#121212"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <path d="m10.5 16.5 3.8 3.8 7.2-8" fill="none" stroke="#121212" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="flex items-center gap-2">
      <LogoMark />
      <span className="font-display text-xl leading-none font-semibold tracking-tighter">Ticketanic</span>
      <span className="hidden rounded-full bg-brand px-2 py-0.5 font-mono text-[0.6875rem] tracking-wide text-brand-ink uppercase min-[400px]:inline">
        for Arbio
      </span>
    </span>
  );
}
