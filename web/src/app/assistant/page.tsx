import { ApiError } from "@/components/ApiError";
import { AssistantPage } from "@/components/assistant/AssistantPage";
import { unwrap } from "@/lib/api";
import { serverApi } from "@/lib/server-api";

export const dynamic = "force-dynamic";
export const metadata = { title: "Tic · Ticketanic" };

export default async function Page() {
  let radar;
  try {
    radar = await unwrap(serverApi.GET("/radar"));
  } catch (error) {
    return <ApiError error={error} />;
  }
  return <AssistantPage initial={radar} />;
}
