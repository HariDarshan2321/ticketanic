"use client";

import { useEffect, useState } from "react";

import { browserApi, type Schemas } from "@/lib/api";

import { GuestChat } from "./GuestChat";
import { VoiceCall } from "./VoiceCall";

type Stay = Schemas["GuestStay"];
type Report = Schemas["GuestReportResponse"];
type Status = Schemas["GuestCaseStatus"];
type View = "home" | "write" | "call" | "report" | "status";

const T = {
  en: { hi: "Hello", stay: "Your stay", write: "Write", call: "Call", report: "Report a problem", what: "What is wrong?", photo: "Photo (optional)", danger: "Urgent: is anyone in danger?", send: "Send", back: "Back", sending: "Sending…", received: "Received", in_progress: "We are on it", done: "Done", next: "Next update by", failed: "That did not work. Please try again or call us." },
  de: { hi: "Hallo", stay: "Ihr Aufenthalt", write: "Schreiben", call: "Anrufen", report: "Problem melden", what: "Was ist los?", photo: "Foto (optional)", danger: "Dringend: ist jemand in Gefahr?", send: "Senden", back: "Zurück", sending: "Wird gesendet…", received: "Eingegangen", in_progress: "Wir sind dran", done: "Erledigt", next: "Nächste Rückmeldung bis", failed: "Das hat nicht geklappt. Bitte erneut versuchen oder anrufen." },
  fr: { hi: "Bonjour", stay: "Votre séjour", write: "Écrire", call: "Appeler", report: "Signaler un problème", what: "Quel est le problème ?", photo: "Photo (facultatif)", danger: "Urgent : quelqu'un est-il en danger ?", send: "Envoyer", back: "Retour", sending: "Envoi…", received: "Reçu", in_progress: "Nous nous en occupons", done: "Terminé", next: "Prochaine mise à jour avant", failed: "Cela n'a pas marché. Réessayez ou appelez-nous." },
  es: { hi: "Hola", stay: "Su estancia", write: "Escribir", call: "Llamar", report: "Informar de un problema", what: "¿Qué pasa?", photo: "Foto (opcional)", danger: "Urgente: ¿alguien está en peligro?", send: "Enviar", back: "Volver", sending: "Enviando…", received: "Recibido", in_progress: "Estamos en ello", done: "Hecho", next: "Próxima actualización antes de las", failed: "No ha funcionado. Inténtelo de nuevo o llámenos." },
  it: { hi: "Ciao", stay: "Il suo soggiorno", write: "Scrivi", call: "Chiama", report: "Segnala un problema", what: "Cosa non va?", photo: "Foto (facoltativa)", danger: "Urgente: qualcuno è in pericolo?", send: "Invia", back: "Indietro", sending: "Invio…", received: "Ricevuto", in_progress: "Ci stiamo lavorando", done: "Fatto", next: "Prossimo aggiornamento entro le", failed: "Non ha funzionato. Riprovi o ci chiami." },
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
    <div className="mx-auto max-w-md space-y-6">
      <header className="space-y-1 text-center">
        <p className="eyebrow">{t.stay}</p>
        <h1 className="font-display text-3xl font-medium">
          {t.hi}
          {stay.guest_name ? `, ${stay.guest_name}` : ""}
        </h1>
        {stay.flat_name && <p className="text-lg">{stay.flat_name}</p>}
        {stay.arrival_date && stay.departure_date && (
          <p className="font-mono text-sm text-muted">
            {stay.arrival_date} → {stay.departure_date}
          </p>
        )}
      </header>

      {view !== "home" && (
        <button className="btn btn-ghost btn-sm" onClick={() => setView("home")}>
          ← {t.back}
        </button>
      )}

      {view === "home" && (
        <div className="grid gap-3">
          <BigButton label={t.write} icon="✎" onClick={() => setView("write")} />
          <BigButton label={t.call} icon="☎" onClick={() => setView("call")} />
          <BigButton label={t.report} icon="!" primary onClick={() => setView("report")} />
        </div>
      )}
      {view === "write" && <GuestChat reservationId={stay.reservation_id} guestToken={token} />}
      {view === "call" && <VoiceCall reservationId={stay.reservation_id} guestToken={token} />}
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
    </div>
  );
}

function BigButton({ label, icon, primary, onClick }: { label: string; icon: string; primary?: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`btn w-full justify-start gap-4 py-5 text-left text-lg ${primary ? "btn-primary" : "btn-secondary"}`}
    >
      <span aria-hidden className="w-6 text-center text-xl">
        {icon}
      </span>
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
