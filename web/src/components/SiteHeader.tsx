"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { NavLinks } from "./NavLinks";

const GUEST_ROUTE = /^\/(g\/|live\/[^/]+\/guest(\/|$))/;

export function SiteHeader() {
  const pathname = usePathname();
  if (GUEST_ROUTE.test(pathname)) {
    return (
      <header className="border-b border-line bg-bg">
        <div className="mx-auto flex max-w-md items-center justify-center px-4 py-3">
          <span className="font-display text-xl font-semibold tracking-tight">Arbio</span>
        </div>
      </header>
    );
  }
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-bg/90 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-8 gap-y-2 px-4 pt-3 sm:px-6 md:flex-nowrap md:py-3">
        <Link href="/radar" className="flex items-baseline gap-2 rounded-sm" aria-label="Ticketanic for Arbio, go to Radar">
          <span className="font-display text-xl font-semibold tracking-tight">Ticketanic</span>
          <span className="rounded-full bg-brand px-2 py-0.5 font-mono text-[0.6875rem] tracking-wide text-brand-ink uppercase">
            for Arbio
          </span>
        </Link>
        <Link href="/login" className="btn btn-ghost btn-sm ml-auto md:order-last">
          Log in
        </Link>
        <NavLinks />
      </div>
    </header>
  );
}
