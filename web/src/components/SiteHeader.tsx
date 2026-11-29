"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { AuthControls } from "./AuthControls";
import { Logo } from "./Logo";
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
        <Link href="/radar" className="rounded-sm" aria-label="Ticketanic for Arbio, go to Radar">
          <Logo />
        </Link>
        <AuthControls />
        <NavLinks />
      </div>
    </header>
  );
}
