"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { browserApi } from "@/lib/api";

// TODO(W2): polish; real 2FA arrives with A5 (Vonage Verify). Fixture code: 123456.
export default function LoginPage() {
  const router = useRouter();
  const [requestId, setRequestId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function submitPassword(form: FormData) {
    const { data } = await browserApi.POST("/auth/login", {
      body: { username: String(form.get("username")), password: String(form.get("password")) },
    });
    setError(data ? null : "Wrong user or password");
    setRequestId(data?.request_id ?? null);
  }

  async function submitCode(form: FormData) {
    if (!requestId) return;
    const { data } = await browserApi.POST("/auth/verify", {
      body: { request_id: requestId, code: String(form.get("code")) },
    });
    if (data?.ok) router.push("/radar");
    else setError("Wrong code");
  }

  const input = "w-full rounded border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900";
  return (
    <div className="mx-auto mt-16 max-w-sm space-y-4">
      <h1 className="text-2xl font-bold">Log in</h1>
      {requestId === null ? (
        <form action={submitPassword} className="space-y-3">
          <input name="username" placeholder="User" className={input} required />
          <input name="password" type="password" placeholder="Password" className={input} required />
          <button className="w-full rounded bg-accent py-2 font-semibold text-white">Send code</button>
        </form>
      ) : (
        <form action={submitCode} className="space-y-3">
          <p className="text-sm text-slate-500">We sent a code by SMS.</p>
          <input name="code" inputMode="numeric" placeholder="Code" className={input} required />
          <button className="w-full rounded bg-accent py-2 font-semibold text-white">Verify</button>
        </form>
      )}
      {error && <p className="text-sm text-urgent">{error}</p>}
    </div>
  );
}
