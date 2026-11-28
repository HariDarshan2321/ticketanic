import { cookies } from "next/headers";
import createClient from "openapi-fetch";

import type { paths } from "./api-types";

/** Server components call the API directly and forward the browser's session cookie. */
export const serverApi = createClient<paths>({
  baseUrl: process.env.API_URL ?? "http://localhost:8000",
  cache: "no-store",
});

serverApi.use({
  async onRequest({ request }) {
    const cookie = (await cookies()).toString();
    if (cookie) request.headers.set("cookie", cookie);
    return request;
  },
});
