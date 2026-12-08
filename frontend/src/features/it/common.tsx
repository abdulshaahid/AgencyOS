"use client";

import { ApiError, errorMessage } from "@/lib/api";
import { formatINR } from "@/lib/format";
import type { Tone } from "@/lib/meta";
import { cn } from "@/lib/cn";

export type Errors = Record<string, string>;

/** Field errors from an API failure, keyed by field (plus `detail` for the general message). */
export function errorsOf(e: unknown): Errors {
  if (e instanceof ApiError) {
    const out: Errors = Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v.join(" ")]));
    for (const [k, v] of Object.entries(e.body ?? {})) {
      if (!(k in out) && !["detail", "code", "errors"].includes(k)) out[k] = Array.isArray(v) ? v.join(" ") : String(v);
    }
    if (!Object.keys(out).length || e.message) out.detail = out.detail ?? e.message;
    return out;
  }
  return { detail: errorMessage(e) };
}

/** ₹ amount, or an em dash when hidden/empty. */
export function Money({ value, className, decimals = 0 }: { value?: string | number | null; className?: string; decimals?: 0 | 2 }) {
  if (value == null || value === "") return <span className={cn("text-subtle", className)}>—</span>;
  return <span className={cn("tabular", className)}>{formatINR(value, { decimals })}</span>;
}

/** A small labelled figure for summary rows (Notion-style: quiet label above, value below). */
export function Figure({ label, value, hint, tone }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: Tone | "danger" }) {
  return (
    <div className="min-w-0">
      <p className="truncate text-[12px] text-muted">{label}</p>
      <p className={cn("mt-0.5 truncate text-[20px] leading-tight font-semibold tabular", tone === "danger" && "text-danger-fg")}>{value}</p>
      {hint && <p className="mt-0.5 truncate text-[12px] text-subtle">{hint}</p>}
    </div>
  );
}

export function Figures({ children, className }: { children: React.ReactNode; className?: string }) {
  return <div className={cn("grid grid-cols-2 gap-x-6 gap-y-4 rounded-lg px-4 py-3 shadow-[inset_0_0_0_1px_var(--border)] sm:grid-cols-4", className)}>{children}</div>;
}

/** Stars 1–5 for client ratings and CSAT. */
export function Stars({ value }: { value: number | null | undefined }) {
  if (!value) return <span className="text-subtle">—</span>;
  return <span className="tabular" title={`${value} of 5`}><span className="text-[var(--c-yellow)]">{"★".repeat(Math.round(value))}</span><span className="text-[var(--border-strong)]">{"★".repeat(5 - Math.round(value))}</span></span>;
}
