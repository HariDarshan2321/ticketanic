"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { REPLAY_ENABLED, VOICE_ENABLED } from "@/lib/features";

const NAV = [
  { href: "/radar", label: "Radar", match: ["/radar", "/cases"] },
  ...(REPLAY_ENABLED ? [{ href: "/replay", label: "Replay", match: ["/replay"] }] : []),
  { href: "/knowledge", label: "Knowledge", match: ["/knowledge"] },
  { href: "/ops/metrics", label: "Metrics", match: ["/ops/metrics"] },
  ...(VOICE_ENABLED ? [{ href: "/live", label: "Live call", match: ["/live"] }] : []),
  { href: "/assistant", label: "Assistant", match: ["/assistant"] },
];

export function NavLinks() {
  const pathname = usePathname();
  return (
    <nav aria-label="Main" className="-mx-4 w-[calc(100%+2rem)] overflow-x-auto px-4 md:mx-0 md:w-auto md:px-0">
      <ul className="flex gap-6">
        {NAV.map((item) => {
          const active = item.match.some((prefix) => pathname.startsWith(prefix));
          return (
            <li key={item.href}>
              <Link
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`block border-b-2 py-2.5 font-display text-[0.9375rem] whitespace-nowrap transition-colors md:py-1 ${
                  active ? "border-ink text-ink" : "border-transparent text-muted hover:text-ink"
                }`}
              >
                {item.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
