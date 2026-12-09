import { differenceInCalendarDays, format, formatDistanceToNowStrict, isToday, isYesterday, parseISO } from "date-fns";

export function toDate(v: string | Date): Date {
  return typeof v === "string" ? (v.length === 10 ? parseISO(v + "T00:00:00") : parseISO(v)) : v;
}

/** Dates and times never break across lines: the spaces inside them are non-breaking. */
const keep = (s: string) => s.replace(/ /g, "\u00a0");

export function fmtDate(v?: string | null, pattern = "d MMM yyyy") {
  return v ? keep(format(toDate(v), pattern)) : "—";
}

export function fmtShortDate(v?: string | null) {
  if (!v) return "—";
  const d = toDate(v);
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return keep(format(d, sameYear ? "d MMM" : "d MMM yy"));
}

export function fmtTime(v?: string | null) {
  return v ? keep(format(toDate(v), "h:mm a")) : "—";
}

export function fmtRelative(v: string) {
  const d = toDate(v);
  if (Date.now() - d.getTime() < 60_000) return "just now";
  return formatDistanceToNowStrict(d, { addSuffix: true });
}

export function fmtDayLabel(v: string) {
  const d = toDate(v);
  if (isToday(d)) return "Today";
  if (isYesterday(d)) return "Yesterday";
  return format(d, "EEE, d MMM");
}

export function dueLabel(v: string | null, done = false): { text: string; tone: "danger" | "warn" | "muted" } | null {
  if (!v) return null;
  const diff = differenceInCalendarDays(toDate(v), new Date());
  if (done) return { text: fmtShortDate(v), tone: "muted" };
  if (diff < 0) return { text: `${-diff}d overdue`, tone: "danger" };
  if (diff === 0) return { text: "Due today", tone: "warn" };
  if (diff === 1) return { text: "Tomorrow", tone: "warn" };
  return { text: fmtShortDate(v), tone: "muted" };
}

export function fmtMinutes(min: number | null | undefined, compact = false): string {
  const m = Math.max(0, Math.round(min ?? 0));
  const h = Math.floor(m / 60);
  const r = m % 60;
  if (compact) return r ? `${h}:${String(r).padStart(2, "0")}` : `${h}h`;
  if (!h) return `${r}m`;
  return r ? `${h}h ${r}m` : `${h}h`;
}

export function fmtHours(min: number) {
  return `${(min / 60).toFixed(1).replace(/\.0$/, "")}h`;
}

export function fmtMoney(v: string | number) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(Number(v));
}

/** Parse "1h 30m", "1:30", "1.5", "90m" into minutes. */
export function parseDuration(input: string): number | null {
  const s = input.trim().toLowerCase();
  if (!s) return null;
  let m: RegExpMatchArray | null;
  if ((m = s.match(/^(\d+):(\d{1,2})$/))) return +m[1] * 60 + +m[2];
  if ((m = s.match(/^(?:(\d+(?:\.\d+)?)\s*h)?\s*(?:(\d+)\s*m)?$/)) && (m[1] || m[2]))
    return Math.round(parseFloat(m[1] ?? "0") * 60) + parseInt(m[2] ?? "0", 10);
  if ((m = s.match(/^\d+(?:\.\d+)?$/))) return Math.round(parseFloat(s) * 60);
  return null;
}

export function isoDate(d: Date) {
  return format(d, "yyyy-MM-dd");
}

/** Indian rupee formatting with lakh/crore grouping: 1234567.5 → "₹12,34,567.50". */
export function formatINR(v: string | number | null | undefined, opts: { decimals?: 0 | 2; symbol?: boolean } = {}) {
  const n = typeof v === "string" ? Number(v) : v ?? 0;
  if (!Number.isFinite(n)) return "—";
  const decimals = opts.decimals ?? 2;
  const s = new Intl.NumberFormat("en-IN", {
    style: opts.symbol === false ? "decimal" : "currency", currency: "INR",
    minimumFractionDigits: decimals, maximumFractionDigits: decimals,
  }).format(n);
  return s;
}

export function fmtBytes(n: number) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
