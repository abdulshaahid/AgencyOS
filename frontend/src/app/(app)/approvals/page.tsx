"use client";

import { useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CaretRightIcon, CheckCircleIcon, CheckIcon, StampIcon, XIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDate, fmtDayLabel, fmtMinutes, fmtRelative, fmtShortDate } from "@/lib/format";
import { LEAVE_TYPE } from "@/lib/meta";
import { useMe } from "@/lib/session";
import type { LeaveRequest, Paginated, Task, Timesheet, TimesheetWeek } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, EmptyState, PageHeader, Skeleton, Tabs } from "@/components/ui/misc";
import { DueDate, PriorityIcon } from "@/features/tasks/bits";
import { useTaskPeek, useTransition } from "@/features/tasks/hooks";
import { Requests, usePendingRequests } from "@/features/approvals/requests";

type Tab = "reviews" | "timesheets" | "leave" | "requests";

export default function ApprovalsPage() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const canReviews = me.capabilities.review_tasks;
  const canTimesheets = me.capabilities.approve_timesheets;
  const canLeave = me.capabilities.approve_leave;
  const tabs = [
    canReviews && "reviews", canTimesheets && "timesheets", canLeave && "leave", "requests",
  ].filter(Boolean) as Tab[];
  const tab = (params.get("tab") as Tab) && tabs.includes(params.get("tab") as Tab) ? (params.get("tab") as Tab) : tabs[0];

  const reviews = useQuery({ queryKey: ["tasks", "reviews"], queryFn: () => api.get<Paginated<Task>>("/tasks", { review: 1, page_size: 200, ordering: "updated_at" }), enabled: canReviews });
  const sheets = useQuery({ queryKey: ["timesheet", "approvals"], queryFn: () => api.get<Paginated<Timesheet>>("/timesheets", { scope: "approvals", page_size: 200 }), enabled: canTimesheets });
  const leave = useQuery({ queryKey: ["leave", "approvals"], queryFn: () => api.get<Paginated<LeaveRequest>>("/leave", { scope: "approvals", page_size: 200 }), enabled: canLeave });

  const requests = usePendingRequests();

  return (
    <div>
      <PageHeader icon={<StampIcon />} title="Approvals" description="Everything waiting on your decision, in one inbox.">
        <Tabs
          value={tab}
          onValueChange={(v) => router.replace(`${pathname}?tab=${v}`, { scroll: false })}
          items={[
            ...(canReviews ? [{ value: "reviews", label: "Task reviews", count: reviews.data?.count }] : []),
            ...(canTimesheets ? [{ value: "timesheets", label: "Timesheets", count: sheets.data?.count }] : []),
            ...(canLeave ? [{ value: "leave", label: "Leave", count: leave.data?.count }] : []),
            { value: "requests", label: "Requests", count: requests.data?.count },
          ]}
        />
      </PageHeader>
      <div key={tab} className="-mt-3 animate-fade">
        {tab === "reviews" && <Reviews tasks={reviews.data?.results} />}
        {tab === "timesheets" && <Timesheets sheets={sheets.data?.results} />}
        {tab === "leave" && <Leave items={leave.data?.results} />}
        {tab === "requests" && <Requests />}
      </div>
    </div>
  );
}

function Clear({ what }: { what: string }) {
  return <EmptyState icon={<CheckCircleIcon />} title="All caught up" description={`No ${what} waiting for you.`} />;
}

function Reviews({ tasks }: { tasks?: Task[] }) {
  const { open } = useTaskPeek();
  const transition = useTransition();
  const [changes, setChanges] = useState<Task | null>(null);
  if (!tasks) return <Skeleton className="h-64" />;
  if (!tasks.length) return <Clear what="task reviews" />;
  return (
    <>
      <div className="flex flex-col [&>*]:shadow-[inset_0_-1px_0_var(--border)]">
        {tasks.map((t) => (
          <div key={t.id} className="flex flex-wrap items-center gap-3 px-1 py-2.5 sm:flex-nowrap">
            <button type="button" onClick={() => open(t.id)} className="-m-1 flex min-w-0 flex-1 items-center gap-2.5 rounded-md p-1 text-left hover-fill">
              <Avatar user={t.assignee} size="md" />
              <div className="min-w-0">
                <p className="truncate text-[14px] font-medium">{t.title}</p>
                <p className="flex items-center gap-1.5 truncate text-[12px] text-muted">
                  {t.project.name}
                  <span>·</span><span>{t.code}</span>
                  <span>·</span>{t.assignee?.full_name ?? "Unassigned"}
                  <span>·</span>submitted {fmtRelative(t.updated_at)}
                </p>
              </div>
            </button>
            <PriorityIcon priority={t.priority} />
            <span className="w-20 text-[12px]"><DueDate date={t.due_date} /></span>
            <div className="flex gap-1.5">
              <Button size="sm" variant="secondary" onClick={() => setChanges(t)}>Request changes</Button>
              <Button size="sm" variant="primary" loading={transition.isPending && transition.variables?.id === t.id} onClick={() => transition.mutate({ id: t.id, status: "DONE" })}><CheckIcon /> Approve</Button>
            </div>
          </div>
        ))}
      </div>
      <ConfirmDialog
        open={!!changes}
        onOpenChange={(o) => !o && setChanges(null)}
        title={`Request changes on ${changes?.code}`}
        description={changes?.title}
        noteLabel="What needs to change?"
        noteRequired
        confirmLabel="Send back"
        loading={transition.isPending}
        onConfirm={(note) => changes && transition.mutate({ id: changes.id, status: "CHANGES_REQUESTED", note }, { onSuccess: () => setChanges(null) })}
      />
    </>
  );
}

function useDecision(base: string, keys: string[][], label: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action, note }: { id: number; action: "approve" | "reject"; note?: string }) => api.post(`${base}/${id}/${action}`, { note }),
    onSuccess: (_d, v) => {
      toast.success(`${label} ${v.action === "approve" ? "approved" : "returned"}`);
      keys.forEach((k) => qc.invalidateQueries({ queryKey: k }));
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

function Timesheets({ sheets }: { sheets?: Timesheet[] }) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [rejecting, setRejecting] = useState<Timesheet | null>(null);
  const decide = useDecision("/timesheets", [["timesheet"]], "Timesheet");
  if (!sheets) return <Skeleton className="h-64" />;
  if (!sheets.length) return <Clear what="timesheets" />;
  return (
    <>
      <div className="flex flex-col [&>*]:shadow-[inset_0_-1px_0_var(--border)]">
        {sheets.map((s) => (
          <div key={s.id}>
            <div className="flex flex-wrap items-center gap-3 px-1 py-2.5 sm:flex-nowrap">
              <button type="button" onClick={() => setExpanded(expanded === s.id ? null : s.id)} className="-m-1 flex min-w-0 flex-1 items-center gap-2 rounded-md p-1 text-left hover-fill">
                <CaretRightIcon className={cn("size-4 shrink-0 text-muted transition-transform duration-150", expanded === s.id && "rotate-90")} />
                <Avatar user={s.user} size="md" />
                <div className="min-w-0">
                  <p className="truncate text-[14px] font-medium">{s.user.full_name}</p>
                  <p className="truncate text-[12px] text-muted">Week of {fmtShortDate(s.week_start)} – {fmtShortDate(s.week_end)} · submitted {s.submitted_at && fmtRelative(s.submitted_at)}</p>
                </div>
              </button>
              <div className="text-right">
                <p className="text-[14px] font-medium tabular">{fmtMinutes(s.total_minutes)}</p>
                <p className="text-[12px] text-muted tabular">{fmtMinutes(s.billable_minutes)} billable</p>
              </div>
              <div className="flex gap-1.5">
                <Button size="sm" variant="secondary" onClick={() => setRejecting(s)}>Return</Button>
                <Button size="sm" variant="primary" loading={decide.isPending && decide.variables?.id === s.id} onClick={() => decide.mutate({ id: s.id, action: "approve" })}><CheckIcon /> Approve</Button>
              </div>
            </div>
            {expanded === s.id && <SheetDetail id={s.id} />}
          </div>
        ))}
      </div>
      <ConfirmDialog open={!!rejecting} onOpenChange={(o) => !o && setRejecting(null)} title={`Return ${rejecting?.user.full_name}'s timesheet`}
        description="They'll be able to edit and resubmit the week." noteLabel="What needs fixing?" noteRequired confirmLabel="Return timesheet"
        loading={decide.isPending} onConfirm={(note) => rejecting && decide.mutate({ id: rejecting.id, action: "reject", note }, { onSuccess: () => setRejecting(null) })} />
    </>
  );
}

function SheetDetail({ id }: { id: number }) {
  const q = useQuery({ queryKey: ["timesheet", "detail", id], queryFn: () => api.get<TimesheetWeek>(`/timesheets/${id}`) });
  if (!q.data) return <div className="px-4 pb-4"><Skeleton className="h-24" /></div>;
  const d = q.data;
  return (
    <div className="mb-3 ml-1 rounded-md bg-callout px-4 py-3 animate-fade sm:ml-14">
      <div className="mb-2 flex flex-wrap gap-1.5">
        {d.projects.map((p) => (
          <Badge key={p.project.id} tone="neutral">{p.project.name} · {fmtMinutes(p.minutes)}</Badge>
        ))}
      </div>
      <ul className="flex flex-col gap-1 text-[14px]">
        {d.entries.map((e) => (
          <li key={e.id} className="flex items-center gap-3">
            <span className="w-24 shrink-0 text-[12px] text-muted">{fmtDayLabel(e.date)}</span>
            <span className="min-w-0 flex-1 truncate">{e.description} <span className="text-[12px] text-muted">· {e.project.name}{e.task && ` · ${e.task.code}`}</span></span>
            {!e.billable && <Badge tone="neutral">Non-billable</Badge>}
            <span className="w-14 text-right tabular">{fmtMinutes(e.minutes)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Leave({ items }: { items?: LeaveRequest[] }) {
  const [rejecting, setRejecting] = useState<LeaveRequest | null>(null);
  const decide = useDecision("/leave", [["leave"]], "Leave request");
  if (!items) return <Skeleton className="h-64" />;
  if (!items.length) return <Clear what="leave requests" />;
  return (
    <>
      <div className="flex flex-col [&>*]:shadow-[inset_0_-1px_0_var(--border)]">
        {items.map((l) => (
          <div key={l.id} className="flex flex-wrap items-center gap-3 px-1 py-2.5 sm:flex-nowrap">
            <Avatar user={l.user} size="md" />
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2 text-[14px] font-medium">{l.user.full_name} <Badge tone="blue">{LEAVE_TYPE[l.leave_type]}</Badge></p>
              <p className="truncate text-[12px] text-muted">
                {fmtDate(l.start_date, "EEE d MMM")}{l.end_date !== l.start_date && ` – ${fmtDate(l.end_date, "EEE d MMM")}`} · {Number(l.days)} day{Number(l.days) === 1 ? "" : "s"}{l.half_day && " (half)"} · “{l.reason}”
              </p>
            </div>
            <div className="flex gap-1.5">
              <Button size="sm" variant="secondary" onClick={() => setRejecting(l)}><XIcon /> Decline</Button>
              <Button size="sm" variant="primary" loading={decide.isPending && decide.variables?.id === l.id} onClick={() => decide.mutate({ id: l.id, action: "approve" })}><CheckIcon /> Approve</Button>
            </div>
          </div>
        ))}
      </div>
      <ConfirmDialog open={!!rejecting} onOpenChange={(o) => !o && setRejecting(null)} title={`Decline ${rejecting?.user.full_name}'s leave`}
        noteLabel="Reason" noteRequired confirmLabel="Decline" danger loading={decide.isPending}
        onConfirm={(note) => rejecting && decide.mutate({ id: rejecting.id, action: "reject", note }, { onSuccess: () => setRejecting(null) })} />
    </>
  );
}
