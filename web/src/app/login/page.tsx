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

  const input = "field";
  return (
    <div className="card mx-auto mt-8 max-w-sm space-y-5 p-6 sm:mt-16 sm:p-8">
      <div>
        <div className="eyebrow">Staff only</div>
        <h1 className="mt-1 font-display text-3xl font-medium">Log in</h1>
      </div>
      {requestId === null ? (
        <form action={submitPassword} className="space-y-3">
          <input name="username" aria-label="User" autoComplete="username" placeholder="User" className={input} required />
          <input name="password" type="password" aria-label="Password" autoComplete="current-password" placeholder="Password" className={input} required />
          <button className="btn btn-primary w-full">Send code</button>
        </form>
      ) : (
        <form action={submitCode} className="space-y-3">
          <p className="text-sm text-muted">We sent a code by SMS.</p>
          <input name="code" inputMode="numeric" aria-label="Code" autoComplete="one-time-code" placeholder="Code" className={input} required />
          <button className="btn btn-primary w-full">Verify</button>
        </form>
      )}
      {error && <p role="alert" className="text-sm text-urgent">{error}</p>}
    </div>
  );
}
