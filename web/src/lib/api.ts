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

/** Server components call the API directly; the browser goes through the /api rewrite. */
export const serverApi = createClient<paths>({
  baseUrl: process.env.API_URL ?? "http://localhost:8000",
  cache: "no-store",
});

export const browserApi = createClient<paths>({ baseUrl: "/api" });

export const liveSocketUrl = (reservationId: string) =>
  `${process.env.NEXT_PUBLIC_API_WS_URL ?? "ws://localhost:8000"}/live/${reservationId}`;

export async function unwrap<T>(call: Promise<{ data?: T; error?: unknown }>): Promise<T> {
  const { data, error } = await call;
  if (data === undefined) {
    throw new Error(`API error: ${JSON.stringify(error)}`);
  }
  return data;
}
