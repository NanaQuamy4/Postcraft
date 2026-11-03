// Times from the server are local times without a zone ("2026-11-04T19:00:00").
// new Date() reads those as local time, which is what we want.

const parse = (iso: string) => new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);

/** "Tue 4 Nov, 7:00 PM" */
export function fmtDateTime(iso: string): string {
  return parse(iso).toLocaleString(undefined, {
    weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
  });
}

/** "7:00 PM" */
export function fmtTime(iso: string): string {
  return parse(iso).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

/** "in 3 hours", "2 days ago", "just now" */
export function fromNow(iso: string): string {
  const diff = parse(iso).getTime() - Date.now();
  const abs = Math.abs(diff);
  const units: [number, Intl.RelativeTimeFormatUnit][] = [[86400000, "day"], [3600000, "hour"], [60000, "minute"]];
  const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
  for (const [ms, unit] of units) {
    if (abs >= ms) return rtf.format(Math.round(diff / ms), unit);
  }
  return "just now";
}

/** Value for <input type="datetime-local">: "2026-11-04T19:00" */
export function toInputValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "2026-11-04" in local time */
export function dayKey(d: Date): string {
  return toInputValue(d).slice(0, 10);
}
