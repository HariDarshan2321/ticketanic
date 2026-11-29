"use client";

import qrcode from "qrcode-generator";
import { useState } from "react";

import { browserApi } from "@/lib/api";

function QrSvg({ text }: { text: string }) {
  const qr = qrcode(0, "M");
  qr.addData(text);
  qr.make();
  const n = qr.getModuleCount();
  const cells: string[] = [];
  for (let r = 0; r < n; r++) for (let c = 0; c < n; c++) if (qr.isDark(r, c)) cells.push(`M${c + 2} ${r + 2}h1v1h-1z`);
  return (
    <svg viewBox={`0 0 ${n + 4} ${n + 4}`} className="size-48 rounded bg-white" role="img" aria-label="QR code of the guest link">
      <path d={cells.join("")} fill="#000" shapeRendering="crispEdges" />
    </svg>
  );
}

export function GuestLinkQr({ reservationId }: { reservationId: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState(false);

  async function mint() {
    const { data } = await browserApi.POST("/guest-links/{reservation_id}", {
      params: { path: { reservation_id: reservationId } },
    });
    if (data) setUrl(`${window.location.origin}${data.path}`);
    else setError(true);
  }

  return (
    <section className="card space-y-3">
      <p className="eyebrow">Guest link</p>
      {url ? (
        <>
          <QrSvg text={url} />
          <a href={url} target="_blank" rel="noreferrer" className="block font-mono text-xs break-all underline">
            {url}
          </a>
        </>
      ) : (
        <button className="btn btn-secondary btn-sm" onClick={mint}>
          Show guest link + QR
        </button>
      )}
      {error && <p className="text-sm text-urgent">Could not create the link.</p>}
    </section>
  );
}
