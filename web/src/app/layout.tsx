import type { Metadata } from "next";
import { Geist_Mono, Inter, Inter_Tight } from "next/font/google";

import { AssistantProvider } from "@/components/assistant/AssistantProvider";
import { TicLauncher } from "@/components/assistant/TicLauncher";
import { SiteHeader } from "@/components/SiteHeader";

import "./globals.css";

const inter = Inter({ subsets: ["latin"], display: "swap", variable: "--font-inter" });
const interTight = Inter_Tight({ subsets: ["latin"], display: "swap", variable: "--font-inter-tight" });
const geistMono = Geist_Mono({ subsets: ["latin"], display: "swap", variable: "--font-geist-mono" });

export const metadata: Metadata = {
  title: "Ticketanic",
  description: "See the iceberg before the guest hits it.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${inter.variable} ${interTight.variable} ${geistMono.variable}`}>
      <body className="min-h-screen">
        <a href="#main" className="btn btn-primary sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50">
          Skip to content
        </a>
        <AssistantProvider>
          <SiteHeader />
          <main id="main" className="mx-auto max-w-6xl px-4 py-8 sm:px-6 sm:py-10">
            {children}
          </main>
          <TicLauncher />
        </AssistantProvider>
      </body>
    </html>
  );
}
