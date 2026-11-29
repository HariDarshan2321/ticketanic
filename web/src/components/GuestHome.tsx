"use client";

import { useEffect, useState } from "react";

import { browserApi, type Schemas } from "@/lib/api";
import { VOICE_ENABLED } from "@/lib/features";

import { GuestChat } from "./GuestChat";
import { VoiceCall } from "./VoiceCall";

type Stay = Schemas["GuestStay"];
type Report = Schemas["GuestReportResponse"];
type Status = Schemas["GuestCaseStatus"];
type View = "home" | "write" | "call" | "report" | "status";

const T = {
  en: { trip: "Your trip", checkin: "Check-in", checkout: "Check-out", support: "Support", help: "Get help with your stay", helpSub: "If you have any trouble, we are here to help. We answer in your language.", hi: "Hello", stay: "Your stay", write: "Write", call: "Call", report: "Report a problem", what: "What is wrong?", photo: "Photo (optional)", danger: "Urgent: is anyone in danger?", send: "Send", back: "Back", sending: "Sending…", received: "Received", in_progress: "We are on it", done: "Done", next: "Next update by", failed: "That did not work. Please try again or call us." },
  de: { trip: "Ihre Reise", checkin: "Check-in", checkout: "Check-out", support: "Support", help: "Hilfe während Ihres Aufenthalts", helpSub: "Wenn etwas nicht stimmt, helfen wir Ihnen. Wir antworten in Ihrer Sprache.", hi: "Hallo", stay: "Ihr Aufenthalt", write: "Schreiben", call: "Anrufen", report: "Problem melden", what: "Was ist los?", photo: "Foto (optional)", danger: "Dringend: ist jemand in Gefahr?", send: "Senden", back: "Zurück", sending: "Wird gesendet…", received: "Eingegangen", in_progress: "Wir sind dran", done: "Erledigt", next: "Nächste Rückmeldung bis", failed: "Das hat nicht geklappt. Bitte erneut versuchen oder anrufen." },
  fr: { trip: "Votre voyage", checkin: "Arrivée", checkout: "Départ", support: "Assistance", help: "De l'aide pendant votre séjour", helpSub: "En cas de problème, nous sommes là. Nous répondons dans votre langue.", hi: "Bonjour", stay: "Votre séjour", write: "Écrire", call: "Appeler", report: "Signaler un problème", what: "Quel est le problème ?", photo: "Photo (facultatif)", danger: "Urgent : quelqu'un est-il en danger ?", send: "Envoyer", back: "Retour", sending: "Envoi…", received: "Reçu", in_progress: "Nous nous en occupons", done: "Terminé", next: "Prochaine mise à jour avant", failed: "Cela n'a pas marché. Réessayez ou appelez-nous." },
  es: { trip: "Su viaje", checkin: "Entrada", checkout: "Salida", support: "Ayuda", help: "Ayuda durante su estancia", helpSub: "Si algo no va bien, estamos aquí. Respondemos en su idioma.", hi: "Hola", stay: "Su estancia", write: "Escribir", call: "Llamar", report: "Informar de un problema", what: "¿Qué pasa?", photo: "Foto (opcional)", danger: "Urgente: ¿alguien está en peligro?", send: "Enviar", back: "Volver", sending: "Enviando…", received: "Recibido", in_progress: "Estamos en ello", done: "Hecho", next: "Próxima actualización antes de las", failed: "No ha funcionado. Inténtelo de nuevo o llámenos." },
  it: { trip: "Il suo viaggio", checkin: "Check-in", checkout: "Check-out", support: "Assistenza", help: "Aiuto durante il soggiorno", helpSub: "Se qualcosa non va, siamo qui. Rispondiamo nella sua lingua.", hi: "Ciao", stay: "Il suo soggiorno", write: "Scrivi", call: "Chiama", report: "Segnala un problema", what: "Cosa non va?", photo: "Foto (facoltativa)", danger: "Urgente: qualcuno è in pericolo?", send: "Invia", back: "Indietro", sending: "Invio…", received: "Ricevuto", in_progress: "Ci stiamo lavorando", done: "Fatto", next: "Prossimo aggiornamento entro le", failed: "Non ha funzionato. Riprovi o ci chiami." },
} as const;
type Lang = keyof typeof T;

const POLL_MS = 10_000;

/** Browser languages (Accept-Language order) first, then the booking language. */
export function pickLang(browser: string[], booking: string): Lang {
  const candidates = [...browser, booking];
  for (const c of candidates) {
    const code = c.slice(0, 2).toLowerCase();
    if (code in T) return code as Lang;
  }
  return "en";
}

const hhmm = (iso: string) =>
  new Date(iso).toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", timeZone: "Europe/Berlin" });

export function GuestHome({ stay, token, browserLangs }: { stay: Stay; token: string; browserLangs: string[] }) {
  const lang = pickLang(browserLangs, stay.language ?? "en");
  const [view, setView] = useState<View>("home");
  const [report, setReport] = useState<Report | null>(null);
  const t = T[lang];

  return (
    <div className="mx-auto max-w-2xl space-y-10">
      <header className="space-y-3">
        <span className="inline-block rounded-md bg-brand px-2 py-1 font-mono text-xs tracking-wide text-brand-ink uppercase">
          {t.stay}
        </span>
        <h1 className="font-display text-5xl font-medium tracking-tight">{t.trip}</h1>
        {stay.flat_name && <p className="text-xl">{stay.flat_name}</p>}
        {stay.guest_name && (
          <p className="text-muted">
            {t.hi}, {stay.guest_name}
          </p>
        )}
      </header>

      {stay.arrival_date && stay.departure_date && (
        <dl className="grid grid-cols-2 border-y border-line">
          <StayDate label={t.checkin} date={stay.arrival_date} time={stay.check_in_time} lang={lang} />
          <StayDate label={t.checkout} date={stay.departure_date} time={stay.check_out_time} lang={lang} border />
        </dl>
      )}

      <section className="space-y-5 border-t border-line pt-8" aria-labelledby="guest-help">
        <div className="space-y-1">
          <p className="eyebrow flex items-center gap-2">
            <span aria-hidden className="size-1.5 rounded-full bg-brand" />
            {t.support}
          </p>
          <h2 id="guest-help" className="font-display text-2xl font-medium">
            {t.help}
          </h2>
          <p className="text-sm text-muted">{t.helpSub}</p>
        </div>

        {view !== "home" && (
          <button className="btn btn-ghost btn-sm rounded-full" onClick={() => setView("home")}>
            ← {t.back}
          </button>
        )}

        {view === "home" && (
          <div className="grid gap-3">
            <PillButton label={t.report} primary onClick={() => setView("report")} />
            <PillButton label={t.write} onClick={() => setView("write")} />
            {VOICE_ENABLED && <PillButton label={t.call} onClick={() => setView("call")} />}
          </div>
        )}
        {view === "write" && <GuestChat reservationId={stay.reservation_id} guestToken={token} />}
        {VOICE_ENABLED && view === "call" && <VoiceCall reservationId={stay.reservation_id} guestToken={token} />}
        {view === "report" && (
          <ReportForm
            token={token}
            lang={lang}
            onDone={(r) => {
              setReport(r);
              setView("status");
            }}
          />
        )}
        {view === "status" && report && <CaseStatus token={token} lang={lang} report={report} />}
      </section>
    </div>
  );
}

function StayDate({ label, date, time, lang, border }: { label: string; date: string; time?: string | null; lang: Lang; border?: boolean }) {
  const day = new Date(`${date}T12:00:00Z`).toLocaleDateString(lang, { weekday: "short", month: "short", day: "numeric", timeZone: "UTC" });
  return (
    <div className={`space-y-1 py-4 ${border ? "border-l border-line pl-4" : ""}`}>
      <dt className="eyebrow">{label}</dt>
      <dd className="text-xl">{day}</dd>
      {time && <dd className="font-mono text-xs text-muted">{time}</dd>}
    </div>
  );
}

function PillButton({ label, primary, onClick }: { label: string; primary?: boolean; onClick: () => void }) {
  return (
    <button onClick={onClick} className={`btn h-12 w-full rounded-full ${primary ? "btn-primary" : "btn-ghost"}`}>
      {label}
    </button>
  );
}

function ReportForm({ token, lang, onDone }: { token: string; lang: Lang; onDone: (r: Report) => void }) {
  const t = T[lang];
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(form: FormData) {
    const text = String(form.get("text") ?? "").trim();
    if (!text) return;
    const photo = form.get("photo");
    if (!(photo instanceof File) || photo.size === 0) form.delete("photo");
    form.set("danger", form.get("danger") ? "true" : "false");
    form.set("language", lang);
    setBusy(true);
    setError(null);
    const { data, error: apiError } = await browserApi.POST("/g/{token}/report", {
      params: { path: { token } },
      body: { text },
      bodySerializer: () => form,
    });
    setBusy(false);
    if (data) onDone(data);
    else setError(typeof apiError?.detail === "string" ? apiError.detail : t.failed);
  }

  return (
    <form action={submit} className="card space-y-4">
      <label className="block space-y-1">
        <span className="font-medium">{t.what}</span>
        <textarea name="text" required maxLength={2000} rows={4} className="field h-auto w-full py-2" />
      </label>
      <label className="block space-y-1">
        <span className="font-medium">{t.photo}</span>
        <input name="photo" type="file" accept="image/jpeg,image/png,image/webp" capture="environment" className="block w-full text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-surface-strong file:px-3 file:py-2 file:font-mono file:text-xs file:uppercase" />
      </label>
      <label className="flex items-center gap-3">
        <input name="danger" type="checkbox" className="size-5" />
        <span>{t.danger}</span>
      </label>
      {error && (
        <p role="alert" className="text-sm text-urgent">
          {error}
        </p>
      )}
      <button className="btn btn-primary w-full py-4 text-lg" disabled={busy}>
        {busy ? t.sending : t.send}
      </button>
    </form>
  );
}

function CaseStatus({ token, lang, report }: { token: string; lang: Lang; report: Report }) {
  const t = T[lang];
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    let alive = true;
    async function poll() {
      const { data } = await browserApi.GET("/g/{token}/cases/{case_id}", {
        params: { path: { token, case_id: report.case_id } },
      });
      if (alive && data) setStatus(data);
    }
    poll();
    const id = setInterval(poll, POLL_MS);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [token, report.case_id]);

  const next = status?.next_update_by ?? report.next_update_by;
  return (
    <div className="space-y-4" aria-live="polite">
      <section className="rounded-card bg-brand p-5 text-brand-ink">
        <p className="font-display text-xl font-medium">{report.line}</p>
      </section>
      <section className="card space-y-2">
        <p className="eyebrow">Ref {report.case_id}</p>
        <p className="text-lg font-medium">{t[status?.state ?? "received"]}</p>
        {status?.guest_line && <p>{status.guest_line}</p>}
        {next && status?.state !== "done" && (
          <p className="font-mono text-sm text-muted">
            {t.next} {hhmm(next)}
          </p>
        )}
      </section>
    </div>
  );
}
