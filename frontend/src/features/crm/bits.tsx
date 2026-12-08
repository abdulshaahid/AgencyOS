"use client";

import { WarningCircleIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/cn";
import { COLOR_TONE, LEAD_PRIORITY, LEAD_STATUS, type FollowUpState, type LeadPriority, type LeadStatus, type TagColor } from "@/lib/crm";
import { fmtRelative, formatINR } from "@/lib/format";
import { format } from "date-fns";
import { Badge } from "@/components/ui/badge";

export function StageBadge({ stage }: { stage: { name: string; color: TagColor } }) {
  return <Badge tone={COLOR_TONE[stage.color] ?? "neutral"}>{stage.name}</Badge>;
}

export function LeadStatusBadge({ status }: { status: LeadStatus }) {
  return <Badge tone={LEAD_STATUS[status].tone}>{LEAD_STATUS[status].label}</Badge>;
}

export function PriorityBadge({ priority }: { priority: LeadPriority }) {
  if (priority === "MEDIUM" || priority === "LOW") return <span className="text-muted">{LEAD_PRIORITY[priority].label}</span>;
  return <Badge tone={LEAD_PRIORITY[priority].tone}>{LEAD_PRIORITY[priority].label}</Badge>;
}

/** "Today 3:30 pm", "Overdue · 2 days ago", or a gentle "No next step". */
export function FollowUp({ at, state, action, className }: { at: string | null; state: FollowUpState; action?: string; className?: string }) {
  if (state === "closed") return <span className={cn("text-subtle", className)}>—</span>;
  if (state === "missing" || !at) return <span className={cn("flex items-center gap-1 text-warning", className)}><WarningCircleIcon className="size-3.5" />No next step</span>;
  const d = new Date(at);
  const label = state === "today" ? `Today ${format(d, "h:mm a")}` : state === "overdue" ? `Overdue · ${fmtRelative(at)}` : format(d, "d MMM, h:mm a");
  return (
    <span className={cn("flex min-w-0 flex-col", className)}>
      <span className={cn("whitespace-nowrap", state === "overdue" && "text-danger-fg", state === "today" && "font-medium")}>{label}</span>
      {action && <span className="truncate text-[12px] text-muted">{action}</span>}
    </span>
  );
}

export function Money({ value, className }: { value?: string | number | null; className?: string }) {
  if (value === undefined) return null;
  return <span className={cn("tabular", className)}>{value === null || Number(value) === 0 ? <span className="text-subtle">—</span> : formatINR(value, { decimals: 0 })}</span>;
}

/** datetime-local value for a Date (local time, minutes precision). */
export function toLocalInput(d: Date) {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Tomorrow at 10:30, the default next follow-up. */
export function defaultNextFollowUp() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  d.setHours(10, 30, 0, 0);
  return toLocalInput(d);
}

export function fromLocalInput(v: string) {
  return v ? new Date(v).toISOString() : null;
}
