"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowSquareOutIcon, CaretRightIcon, ChatCircleIcon, CheckCircleIcon, CheckIcon, PlusIcon, XIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { APPROVAL_KIND, APPROVAL_STATUS, type ApprovalRequest } from "@/lib/crm";
import { fmtDate, fmtRelative } from "@/lib/format";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, Segmented, Skeleton } from "@/components/ui/misc";
import { Money } from "@/features/crm/bits";

type Box = "pending" | "mine" | "decided" | "all";
const DECISION: Record<string, string> = { APPROVED: "approved", REJECTED: "rejected", COMMENTED: "commented", SUBMITTED: "submitted", CANCELLED: "cancelled", ESCALATED: "escalated", AUTO_APPROVED: "auto-approved", DELEGATED: "delegated" };

export function usePendingRequests() {
  return useQuery({ queryKey: ["approval-requests", "pending"], queryFn: () => api.get<Paginated<ApprovalRequest>>("/approvals/requests", { box: "pending", page_size: 200 }) });
}

/** Generic approval requests (expenses, discounts, refunds, reassignments…) run through the approval engine. */
export function Requests() {
  const me = useMe();
  const oversight = hasPermission(me, "approvals.view");
  const [box, setBox] = useState<Box>("pending");
  const [creating, setCreating] = useState(false);
  const list = useQuery({
    queryKey: ["approval-requests", box],
    queryFn: () => api.get<Paginated<ApprovalRequest>>("/approvals/requests", { box: box === "all" ? undefined : box, page_size: 100 }),
  });
  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <Segmented value={box} onChange={setBox} options={[
          { value: "pending", label: "Waiting for me" }, { value: "mine", label: "My requests" }, { value: "decided", label: "Decided by me" },
          ...(oversight ? [{ value: "all" as Box, label: "All" }] : []),
        ]} />
        <Button size="sm" variant="ghost" onClick={() => setCreating(true)}><PlusIcon /> New request</Button>
      </div>
      {!list.data ? <Skeleton className="h-64" /> : !list.data.results.length ? (
        <EmptyState icon={<CheckCircleIcon />} title={box === "pending" ? "All caught up" : "Nothing here"} description={box === "pending" ? "No requests are waiting on your decision." : undefined} />
      ) : (
        <div className="flex flex-col [&>*]:shadow-[inset_0_-1px_0_var(--border)]">
          {list.data.results.map((r) => <RequestRow key={r.id} r={r} />)}
        </div>
      )}
      <NewRequestDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function RequestRow({ r }: { r: ApprovalRequest }) {
  const me = useMe();
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const [dialog, setDialog] = useState<"reject" | "comment" | "cancel" | null>(null);
  const act = useMutation({
    mutationFn: ({ action, comment }: { action: string; comment?: string }) => api.post<ApprovalRequest>(`/approvals/requests/${r.id}/${action}`, { comment: comment ?? "" }),
    onSuccess: (_d, { action }) => {
      toast.success(action === "approve" ? "Approved" : action === "reject" ? "Rejected" : action === "cancel" ? "Cancelled" : "Comment added");
      qc.invalidateQueries({ queryKey: ["approval-requests"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      setDialog(null);
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const st = APPROVAL_STATUS[r.status];
  const mine = r.requester.id === me.id;

  return (
    <div>
      <div className="flex flex-wrap items-center gap-3 px-1 py-2.5 sm:flex-nowrap">
        <button type="button" onClick={() => setOpen(!open)} className="-m-1 flex min-w-0 flex-1 items-center gap-2.5 rounded-md p-1 text-left hover-fill">
          <CaretRightIcon className={cn("size-3.5 shrink-0 text-muted transition-transform duration-150", open && "rotate-90")} />
          <Avatar user={r.requester} size="md" />
          <div className="min-w-0 flex-1">
            <p className="flex flex-wrap items-center gap-2 text-[14px] font-medium">
              <span className="truncate">{r.title}</span>
              <Badge tone="neutral">{APPROVAL_KIND[r.kind] ?? r.kind}</Badge>
              {r.status !== "PENDING" && <Badge tone={st.tone}>{st.label}</Badge>}
            </p>
            <p className="truncate text-[12px] text-muted">
              {r.requester.full_name}{r.department && ` · ${r.department.name}`} · {fmtRelative(r.created_at)}
              {r.status === "PENDING" && ` · level ${r.current_level} of ${r.total_levels}${r.pending_approvers.length ? ` with ${r.pending_approvers.map((u) => u.full_name).join(", ")}` : ""}`}
            </p>
          </div>
          {r.amount && <Money value={r.amount} className="shrink-0 text-[14px] font-medium" />}
        </button>
        {r.status === "PENDING" && (r.can_decide || mine) && (
          <div className="flex gap-1.5">
            {mine && !r.can_decide && <Button size="sm" variant="ghost" onClick={() => setDialog("cancel")}>Withdraw</Button>}
            {r.can_decide && <Button size="sm" variant="ghost" aria-label="Comment" onClick={() => setDialog("comment")}><ChatCircleIcon /></Button>}
            {r.can_decide && <Button size="sm" variant="secondary" onClick={() => setDialog("reject")}><XIcon /> Reject</Button>}
            {r.can_decide && <Button size="sm" variant="primary" loading={act.isPending && act.variables?.action === "approve"} onClick={() => act.mutate({ action: "approve" })}><CheckIcon /> Approve</Button>}
          </div>
        )}
      </div>
      {open && (
        <div className="mb-3 ml-1 rounded-md bg-callout px-4 py-3 text-[14px] animate-fade sm:ml-14">
          {r.description && <p className="mb-2 whitespace-pre-wrap">{r.description}</p>}
          {r.subject_label && (
            <p className="mb-2 text-muted">About: {r.subject_link ? <Link href={r.subject_link} className="inline-flex items-center gap-1 text-foreground underline decoration-[var(--border-strong)] underline-offset-2">{r.subject_label}<ArrowSquareOutIcon className="size-3.5" /></Link> : r.subject_label}</p>
          )}
          {r.policy_name && <p className="mb-2 text-[12px] text-subtle">Policy: {r.policy_name}</p>}
          <ol className="flex flex-col gap-1.5">
            {r.actions.map((a) => (
              <li key={a.id} className="flex gap-2">
                <span className="w-28 shrink-0 text-[12px] text-muted">{fmtDate(a.created_at, "d MMM, h:mm a")}</span>
                <span className="min-w-0">
                  <span className="font-medium">{a.actor?.full_name ?? "System"}</span>
                  {a.on_behalf_of && <span className="text-muted"> for {a.on_behalf_of.full_name}</span>}
                  <span className="text-muted"> {DECISION[a.decision] ?? a.decision.toLowerCase()}{a.level ? ` (level ${a.level})` : ""}</span>
                  {a.comment && <span className="block text-muted">“{a.comment}”</span>}
                </span>
              </li>
            ))}
          </ol>
        </div>
      )}
      <ConfirmDialog open={dialog === "reject"} onOpenChange={(o) => !o && setDialog(null)} title={`Reject “${r.title}”`} noteLabel="Reason" noteRequired danger confirmLabel="Reject"
        loading={act.isPending} onConfirm={(comment) => act.mutate({ action: "reject", comment })} />
      <ConfirmDialog open={dialog === "comment"} onOpenChange={(o) => !o && setDialog(null)} title="Ask a question" description="The request stays with you; the requester is notified." noteLabel="Comment" noteRequired confirmLabel="Send"
        loading={act.isPending} onConfirm={(comment) => act.mutate({ action: "comment", comment })} />
      <ConfirmDialog open={dialog === "cancel"} onOpenChange={(o) => !o && setDialog(null)} title="Withdraw this request?" confirmLabel="Withdraw" danger
        loading={act.isPending} onConfirm={(comment) => act.mutate({ action: "cancel", comment })} />
    </div>
  );
}

function NewRequestDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const blank = { kind: "EXPENSE", title: "", amount: "", description: "" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useMutation({
    mutationFn: () => api.post<ApprovalRequest>("/approvals/requests", f),
    onSuccess: (r) => {
      toast.success(r.status === "APPROVED" ? "Approved automatically" : "Request sent");
      qc.invalidateQueries({ queryKey: ["approval-requests"] });
      setF(blank); setErrors({}); onOpenChange(false);
    },
    onError: (e) => {
      if (e instanceof ApiError && e.body && typeof e.body === "object") setErrors(Object.fromEntries(Object.entries(e.body as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v) ? v.join(" ") : String(v)])));
      else toast.error(errorMessage(e));
    },
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New approval request" description="It goes to the approvers your company's policy names for this kind and amount."
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="req-form" loading={save.isPending}>Send</Button></>}>
      <form id="req-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Kind" error={errors.kind}>
          <Select value={f.kind} onChange={set("kind")}>
            <option value="EXPENSE">Expense</option><option value="PURCHASE">Purchase</option><option value="FINANCIAL_ADJUSTMENT">Financial adjustment</option>
          </Select>
        </Field>
        <Field label="Amount (₹)" required error={errors.amount}><Input type="number" min="1" step="0.01" inputMode="decimal" value={f.amount} onChange={set("amount")} /></Field>
        <Field label="Title" required className="sm:col-span-2" error={errors.title}><Input autoFocus value={f.title} onChange={set("title")} placeholder="Laptop for the new designer" /></Field>
        <Field label="Details" className="sm:col-span-2"><Textarea rows={3} value={f.description} onChange={set("description")} placeholder="Why it's needed, vendor, quotes…" /></Field>
      </form>
    </Dialog>
  );
}
