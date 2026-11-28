import { StaffConsole } from "@/components/StaffConsole";

export default async function StaffPage({ params }: { params: Promise<{ rsv: string }> }) {
  const { rsv } = await params;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Live call · {rsv}</h1>
      <StaffConsole reservationId={rsv} />
    </div>
  );
}
