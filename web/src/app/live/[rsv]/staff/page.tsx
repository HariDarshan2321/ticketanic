import { StaffConsole } from "@/components/StaffConsole";
import { PageHeader } from "@/components/ui";

export default async function StaffPage({ params }: { params: Promise<{ rsv: string }> }) {
  const { rsv } = await params;
  return (
    <div>
      <PageHeader eyebrow="Staff side" title="Live call" meta={rsv} />
      <StaffConsole reservationId={rsv} />
    </div>
  );
}
