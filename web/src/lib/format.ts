const timeFormat = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Berlin",
  weekday: "short",
  hour: "2-digit",
  minute: "2-digit",
});

export const berlinTime = (iso: string | null | undefined) =>
  iso ? timeFormat.format(new Date(iso)) : "–";
