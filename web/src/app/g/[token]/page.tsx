import type { Metadata } from "next";
import { headers } from "next/headers";

import { GuestHome } from "@/components/GuestHome";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata: Metadata = { title: "Your stay", referrer: "no-referrer", robots: "noindex, nofollow" };

export default async function GuestLinkPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  let stay;
  try {
    ({ data: stay } = await serverApi.GET("/g/{token}", { params: { path: { token } } }));
  } catch {
    stay = undefined;
  }
  if (!stay) return <LinkNotValid />;
  const accept = (await headers()).get("accept-language") ?? "";
  const browserLangs = accept.split(",").map((part) => (part.split(";")[0] ?? "").trim()).filter(Boolean);
  return <GuestHome stay={stay} token={token} browserLangs={browserLangs} />;
}

function LinkNotValid() {
  return (
    <div className="mx-auto max-w-md space-y-3 text-center">
      <h1 className="font-display text-3xl font-medium">This link does not work any more</h1>
      <p className="text-muted">
        It may have expired after your stay. Please use the link in your latest message from us, or reply to that
        message and we help you.
      </p>
    </div>
  );
}
