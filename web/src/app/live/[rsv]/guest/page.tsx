import { GuestChat } from "@/components/GuestChat";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";

/** Demo view of the guest side: a signed `?t=` link, or a fresh one minted for logged-in staff. */
export default async function GuestPage({
  params,
  searchParams,
}: {
  params: Promise<{ rsv: string }>;
  searchParams: Promise<{ t?: string }>;
}) {
  const { rsv } = await params;
  let token = (await searchParams).t;
  if (!token) {
    const { data } = await serverApi
      .POST("/guest-links/{reservation_id}", { params: { path: { reservation_id: rsv } } })
      .catch(() => ({ data: undefined }));
    token = data?.token;
  }
  if (!token) {
    return (
      <div className="mx-auto max-w-md space-y-3 text-center">
        <h1 className="font-display text-3xl font-medium">This page needs a guest link</h1>
        <p className="text-muted">Open the link from your message, or log in as staff to preview it.</p>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="text-center font-display text-3xl font-medium">How can we help?</h1>
      <GuestChat reservationId={rsv} guestToken={token} />
    </div>
  );
}
