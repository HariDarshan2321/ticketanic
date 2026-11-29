import createClient from "openapi-fetch";

import type { components, paths } from "./api-types";

export type Schemas = components["schemas"];
export type Case = Schemas["Case"];
export type CaseSummary = Schemas["CaseSummary"];
export type Evidence = Schemas["Evidence"];
export type KBFix = Schemas["KBFix"];
export type CardRecord = Schemas["CardRecord"];
export type ReplayState = Schemas["ReplayState"];
export type LiveTip = Schemas["LiveTip"];
export type LiveServerMessage = Schemas["LiveServerMessage"];
export type LiveClientMessage = Schemas["LiveClientMessage"];
export type OpsMetrics = Schemas["OpsMetrics"];
export type ClickHouseQuery = Schemas["ClickHouseQuery"];
export type NightBrief = Schemas["NightBrief"];
export type TruthMeter = Schemas["TruthMeter"];
export type PcmChunk = { audio_b64: string; sample_rate: number };

/** Gradium PCM chunks for the night brief; NDJSON, so it skips the typed client. */
export async function nightBriefAudio(at: string): Promise<PcmChunk[]> {
  const res = await fetch(`/api/briefs/night/audio?at=${encodeURIComponent(at)}`, { credentials: "same-origin" });
  if (!res.ok) return [];
  const body = await res.text();
  return body
    .split("\n")
    .filter(Boolean)
    .map((line) => JSON.parse(line) as PcmChunk);
}
export type OpsTurnResponse = Schemas["OpsTurnResponse"];
export type OpsToolCall = Schemas["OpsToolCall"];
export type OpsPending = Schemas["OpsPending"];
export type OpsLiveServerMessage = Schemas["OpsLiveServerMessage"];
export type OpsLiveClientMessage = Schemas["OpsLiveClientMessage"];

/** The browser goes through the /api rewrite so the session cookie stays first-party. */
export const browserApi = createClient<paths>({ baseUrl: "/api", credentials: "same-origin" });

const AUTH_PATHS = ["/api/auth/login", "/api/auth/verify", "/api/auth/me"];

browserApi.use({
  onResponse({ response, request }) {
    const path = new URL(request.url).pathname;
    if (response.status === 401 && !AUTH_PATHS.includes(path)) window.location.assign("/login");
    return response;
  },
});

export class UnauthorizedError extends Error {}

export const liveSocketUrl = (reservationId: string, ticket?: string, query: Record<string, string> = {}) => {
  const params = new URLSearchParams(ticket ? { ...query, ticket } : query).toString();
  return `${process.env.NEXT_PUBLIC_API_WS_URL ?? "ws://localhost:8000"}/live/${reservationId}${params ? `?${params}` : ""}`;
};

export const opsSocketUrl = (ticket: string, conversationId?: string) =>
  `${process.env.NEXT_PUBLIC_API_WS_URL ?? "ws://localhost:8000"}/ops/assistant/live?ticket=${encodeURIComponent(ticket)}` +
  (conversationId ? `&conversation_id=${encodeURIComponent(conversationId)}` : "");

export async function unwrap<T>(
  call: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await call;
  if (response.status === 401) throw new UnauthorizedError("login required");
  if (data === undefined) {
    throw new Error(`API error: ${JSON.stringify(error)}`);
  }
  return data;
}
