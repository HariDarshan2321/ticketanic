import { GuestChat } from "@/components/GuestChat";

export default async function GuestPage({ params }: { params: Promise<{ rsv: string }> }) {
  const { rsv } = await params;
  return (
    <div className="space-y-4">
      <h1 className="text-center font-display text-3xl font-medium">How can we help?</h1>
      <GuestChat reservationId={rsv} />
    </div>
  );
}
