import type { Metadata } from "next";
import Link from "next/link";

import "./globals.css";

export const metadata: Metadata = {
  title: "Ticketanic",
  description: "See the iceberg before the guest hits it.",
};

const NAV = [
  { href: "/radar", label: "Radar" },
  { href: "/replay", label: "Replay" },
  { href: "/knowledge", label: "Knowledge" },
  { href: "/live", label: "Live call" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen font-sans">
        <header className="border-b border-slate-200 bg-white/80 backdrop-blur dark:border-slate-800 dark:bg-slate-900/80">
          <nav className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3">
            <Link href="/radar" className="text-lg font-bold tracking-tight text-accent">
              Ticketanic
            </Link>
            {NAV.map((item) => (
              <Link
                key={item.href}
                href={item.href}
                className="text-sm text-slate-600 hover:text-accent dark:text-slate-300"
              >
                {item.label}
              </Link>
            ))}
            <Link href="/login" className="ml-auto text-sm text-slate-500 hover:text-accent">
              Log in
            </Link>
          </nav>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}
