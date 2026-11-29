"use client";

import Image from "next/image";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { LogoMark } from "@/components/Logo";
import { browserApi } from "@/lib/api";

import "./login.css";

const benefits = [
  {
    title: "Spot guest issues early",
    description: "See what needs attention across your properties in one place.",
    icon: "M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21a2 2 0 0 0 4 0M12 2V1",
  },
  {
    title: "Assign the right owner",
    description: "Route each issue to the right team or partner, fast.",
    icon: "M15.5 7a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0ZM6 20v-2a6 6 0 0 1 12 0v2M17.2 4.1a3 3 0 0 1 1 5.8M22 20v-2a5 5 0 0 0-2.6-4.4M6.8 4.1a3 3 0 0 0-1 5.8M2 20v-2a5 5 0 0 1 2.6-4.4",
  },
  {
    title: "Track fixes, evidence, and history",
    description: "Keep a clear record of what was done, with photos, notes, and a full timeline.",
    icon: "m12 2 10 5.5L12 13 2 7.5 12 2ZM2 12l10 5.5L22 12M2 16.5 12 22l10-5.5",
  },
] as const;

type Feedback = { message: string; invalidCode?: boolean };

export default function LoginPage() {
  const router = useRouter();
  const [requestId, setRequestId] = useState<string | null>(null);
  const [username, setUsername] = useState("");
  const [code, setCode] = useState("");
  const [position, setPosition] = useState(0);
  const [error, setError] = useState<Feedback | null>(null);
  const [pending, setPending] = useState(false);
  const [resending, setResending] = useState(false);
  const [resent, setResent] = useState(false);
  const verifying = requestId !== null && !resending;
  const slotCount = Math.max(6, code.length);
  const notice = error ? "staff-login-error" : undefined;

  async function submitPassword(form: FormData) {
    setError(null);
    setPending(true);
    try {
      const { data, response } = await browserApi.POST("/auth/login", {
        body: { username, password: String(form.get("password")) },
      });
      if (data) {
        setRequestId(data.request_id);
        setCode("");
        setPosition(0);
        setResent(resending);
        setResending(false);
      } else {
        setError({ message: response.status === 401
          ? "Incorrect username or password. Try again."
          : response.status === 429
            ? "Too many attempts. Wait a moment and try again."
            : "Couldn’t send a code. Please try again." });
      }
    } catch {
      setError({ message: "Couldn’t connect. Please try again." });
    } finally {
      setPending(false);
    }
  }

  async function submitCode(form: FormData) {
    if (!requestId) return;
    setError(null);
    setPending(true);
    try {
      const { data, response } = await browserApi.POST("/auth/verify", {
        body: { request_id: requestId, code: String(form.get("code")) },
      });
      if (data?.ok) {
        router.push("/radar");
        return;
      }
      setError(response.status === 401
        ? { message: "Incorrect or expired code. Try again.", invalidCode: true }
        : { message: response.status === 429
          ? "Too many attempts. Wait or request a new code."
          : "Couldn’t verify the code. Please try again." });
    } catch {
      setError({ message: "Couldn’t connect. Please try again." });
    }
    setPending(false);
  }

  function backToLogin() {
    setRequestId(null);
    setCode("");
    setPosition(0);
    setError(null);
    setResent(false);
    setResending(false);
  }

  return (
    <div id="staff-login" className="staff-login">
      <section className="staff-login-form card" aria-labelledby="staff-login-title"
        data-state={verifying ? error ? "error" : resent ? "resent" : "code" : undefined}>
        <header className="staff-login-heading">
          <p className="eyebrow">Staff only</p>
          <h1 id="staff-login-title">{verifying ? "Verify your identity" : resending ? "Send a new code" : "Log in"}</h1>
          <p id="staff-login-help">
            {verifying
              ? resent && !error
                ? "We sent a new code to your registered phone."
                : "Enter the SMS code sent to your registered phone."
              : resending
                ? "Enter your password again to request a new code."
                : "Use your password, then verify with an SMS code."}
          </p>
        </header>

        {verifying ? (
          <form key="verify" action={submitCode} aria-busy={pending} className="staff-login-verification">
            {!error && (
              <p role="status" className={resent ? "staff-login-notice staff-login-notice-success" : "staff-login-notice"}>
                <span className="staff-login-check" aria-hidden="true">✓</span>
                {resent ? "A new code was sent" : "Password verified"}
              </p>
            )}
            <div className="staff-login-code" data-invalid={error?.invalidCode || undefined}>
              <input
                name="code"
                aria-label="SMS verification code"
                aria-describedby={notice ? `staff-login-help ${notice}` : "staff-login-help"}
                aria-invalid={error?.invalidCode || undefined}
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{4,8}"
                value={code}
                onSelect={event => setPosition(event.currentTarget.selectionStart ?? code.length)}
                onClick={event => {
                  if (event.detail !== 1) return;
                  const input = event.currentTarget;
                  const { left, width } = input.getBoundingClientRect();
                  const index = Math.max(0, Math.min(code.length, Math.floor((event.clientX - left) / width * slotCount)));
                  input.setSelectionRange(index, index);
                  setPosition(index);
                }}
                onChange={event => {
                  const value = event.currentTarget.value.replace(/[^0-9]/g, "").slice(0, 8);
                  setCode(value);
                  setPosition(Math.min(event.currentTarget.selectionStart ?? value.length, value.length));
                  if (error?.invalidCode) setError(null);
                }}
                required
                autoFocus
              />
              <div className="staff-login-slots" aria-hidden="true" style={{ gridTemplateColumns: `repeat(${slotCount}, minmax(0, 1fr))` }}>
                {Array.from({ length: slotCount }, (_, index) => (
                  <span key={index} data-active={index === Math.min(position, slotCount - 1)}>
                    {code[index] || <span className="staff-login-slot-placeholder">{resent ? "" : "–"}</span>}
                  </span>
                ))}
              </div>
            </div>
            {error && <ErrorMessage message={error.message} />}
            <button className="btn btn-primary staff-login-submit" disabled={pending}>
              {pending ? "Verifying…" : error?.invalidCode ? "Try again" : "Verify code"}
            </button>
            <div className="staff-login-links">
              <button type="button" className="link" disabled={pending} onClick={() => { setError(null); setResending(true); }}>
                Send a new code
              </button>
              <button type="button" className="link" disabled={pending} onClick={backToLogin}>Back to log in</button>
            </div>
          </form>
        ) : (
          <form key={resending ? "resend" : "login"} action={submitPassword} aria-busy={pending} className="staff-login-credentials">
            <input
              name="username"
              aria-label="User"
              aria-describedby={notice}
              autoComplete="username"
              autoCapitalize="none"
              spellCheck={false}
              placeholder="User"
              className="field"
              value={username}
              onChange={event => setUsername(event.currentTarget.value)}
              required
            />
            <input
              name="password"
              type="password"
              aria-label="Password"
              aria-describedby={notice}
              autoComplete="current-password"
              placeholder="Password"
              className="field"
              autoFocus={resending}
              required
            />
            {error && <ErrorMessage message={error.message} />}
            <button className="btn btn-primary staff-login-submit" disabled={pending}>
              {pending ? "Sending…" : resending ? "Send a new code" : "Send code"}
            </button>
            {resending && (
              <div className="staff-login-links">
                <button type="button" className="link" disabled={pending} onClick={() => { setError(null); setResending(false); }}>
                  Back to verification
                </button>
              </div>
            )}
          </form>
        )}
        <p className="staff-login-step">Step {verifying ? 2 : 1} of 2</p>
        <a href="/api/auth/jury" className="btn btn-secondary staff-login-submit">
          Jury login (no password, no SMS)
        </a>
      </section>

      <aside className="staff-login-intro card" aria-labelledby="staff-login-intro-title">
        <div className="staff-login-brand"><LogoMark size={44} /> <span>Ticketanic</span></div>
        <h2 id="staff-login-intro-title">Operations clarity for every stay</h2>
        <p className="staff-login-lead">
          Ticketanic is a hospitality operations platform that helps your team spot, assign, and resolve guest and property issues so every stay runs smoothly.
        </p>
        <ul className="staff-login-benefits">
          {benefits.map(benefit => (
            <li key={benefit.title}>
              <span className="staff-login-benefit-icon">
                <svg aria-hidden="true" width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d={benefit.icon} />
                </svg>
              </span>
              <div>
                <h3>{benefit.title}</h3>
                <p>{benefit.description}</p>
              </div>
            </li>
          ))}
        </ul>
        <Image className="staff-login-art" src="/login-hospitality.svg" width={440} height={398} alt="" priority unoptimized />
      </aside>
    </div>
  );
}

function ErrorMessage({ message }: { message: string }) {
  return (
    <p id="staff-login-error" role="alert" className="staff-login-notice staff-login-notice-error">
      <span aria-hidden="true">!</span>{message}
    </p>
  );
}
