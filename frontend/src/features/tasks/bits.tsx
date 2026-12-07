"use client";

import { CaretDoubleUpIcon, CaretDownIcon, CaretUpIcon, EqualsIcon } from "@phosphor-icons/react";
import { cn } from "@/lib/cn";
import { dueLabel } from "@/lib/format";
import { PRIORITY, TASK_STATUS } from "@/lib/meta";
import type { Priority, TaskStatus } from "@/lib/types";
import { Badge } from "@/components/ui/badge";

export function StatusBadge({ status }: { status: TaskStatus }) {
  const m = TASK_STATUS[status];
  return <Badge tone={m.tone} dot>{m.label}</Badge>;
}

const PRIO_ICON = { URGENT: CaretDoubleUpIcon, HIGH: CaretUpIcon, MEDIUM: EqualsIcon, LOW: CaretDownIcon };
const PRIO_COLOR = { URGENT: "text-[var(--c-red)]", HIGH: "text-[var(--c-orange)]", MEDIUM: "text-muted", LOW: "text-subtle" };

export function PriorityIcon({ priority, withLabel }: { priority: Priority; withLabel?: boolean }) {
  const Icon = PRIO_ICON[priority];
  return (
    <span className="inline-flex items-center gap-1" title={`${PRIORITY[priority].label} priority`}>
      <Icon className={cn("size-4", PRIO_COLOR[priority])} weight="bold" />
      {withLabel && <span>{PRIORITY[priority].label}</span>}
    </span>
  );
}

export function DueDate({ date, done }: { date: string | null; done?: boolean }) {
  const d = dueLabel(date, done);
  if (!d) return <span className="text-subtle">—</span>;
  return (
    <span className={cn("whitespace-nowrap tabular", d.tone === "danger" && "text-danger-fg", d.tone === "warn" && "text-warning", d.tone === "muted" && "text-muted")}>
      {d.text}
    </span>
  );
}

/** Label shown on workflow buttons for each target status. */
export function transitionLabel(from: TaskStatus, to: TaskStatus, isReviewer: boolean): string {
  if (to === "IN_PROGRESS") return from === "DONE" ? "Reopen" : from === "IN_REVIEW" ? (isReviewer ? "Send back" : "Withdraw") : from === "CHANGES_REQUESTED" ? "Resume work" : "Start work";
  if (to === "IN_REVIEW") return from === "CHANGES_REQUESTED" ? "Resubmit for review" : "Submit for review";
  if (to === "DONE") return from === "IN_REVIEW" ? "Approve" : "Mark done";
  if (to === "CHANGES_REQUESTED") return "Request changes";
  if (to === "TODO") return "Move to To do";
  return "Move to Backlog";
}
