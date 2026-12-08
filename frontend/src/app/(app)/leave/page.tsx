"use client";

import { useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addDays } from "date-fns";
import { AirplaneTiltIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { fmtDate, isoDate, toDate } from "@/lib/format";
import { LEAVE_STATUS, LEAVE_TYPE } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { LeaveBalance, LeaveRequest, LeaveType, Paginated } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Progress } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, Segmented, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

export default function LeavePage() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const canTeam = me.capabilities.approve_leave;
  const view = canTeam && params.get("view") === "team" ? "team" : "mine";
  const [requesting, setRequesting] = useState(false);
  return (
    <div>
      <PageHeader icon={<AirplaneTiltIcon />} title="Leave" description="Request time off and track your balance.">
        <ViewBar views={canTeam ? <Segmented value={view} onChange={(v) => router.replace(`${pathname}?view=${v}`, { scroll: false })}
            options={[{ value: "mine", label: "My leave" }, { value: "team", label: hasPermission(me, "leave.view", "all") ? "Everyone" : "My team" }]} /> : undefined}>
          <Button variant="primary" size="sm" onClick={() => setRequesting(true)}><PlusIcon /> Request leave</Button>
        </ViewBar>
      </PageHeader>
      <div key={view} className="animate-fade">{view === "team" ? <TeamLeave /> : <MyLeave />}</div>
      <RequestDialog open={requesting} onOpenChange={setRequesting} />
    </div>
  );
}

function useBalance() {
  return useQuery({ queryKey: ["leave", "balance"], queryFn: () => api.get<LeaveBalance[]>("/leave/balance") });
}

function MyLeave() {
  const qc = useQueryClient();
  const balance = useBalance();
  const list = useQuery({ queryKey: ["leave", "mine"], queryFn: () => api.get<Paginated<LeaveRequest>>("/leave", { page_size: 100 }) });
  const [cancelling, setCancelling] = useState<LeaveRequest | null>(null);
  const cancel = useMutation({
    mutationFn: (id: number) => api.post(`/leave/${id}/cancel`),
    onSuccess: () => { toast.success("Leave request cancelled"); setCancelling(null); qc.invalidateQueries({ queryKey: ["leave"] }); },
  });
  return (
    <div className="flex flex-col gap-8">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {balance.data ? balance.data.map((b) => (
          <Card key={b.type} className="p-5">
            <p className="text-[13px] font-medium text-muted">{b.label} leave</p>
            <p className="mt-2 text-[28px] leading-none font-semibold tabular">
              {b.remaining == null ? b.used : b.remaining}
              <span className="ml-1 text-[14px] font-normal text-muted">{b.remaining == null ? "days taken" : `of ${b.allowance} left`}</span>
            </p>
            {b.allowance > 0 && <Progress className="mt-4 h-2" value={((b.used + b.pending) / b.allowance) * 100} tone={b.remaining === 0 ? "danger" : "primary"} />}
            <p className="mt-1.5 text-[12px] text-muted">{b.used} used{b.pending > 0 && ` · ${b.pending} pending`}</p>
          </Card>
        )) : [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-32 rounded-xl" />)}
      </div>
      <section>
        <h2 className="mb-2 text-[20px] font-semibold">Requests</h2>
        <div>
          {!list.data ? <Skeleton className="h-32" /> : list.data.results.length === 0 ? <EmptyState icon={<AirplaneTiltIcon />} title="No leave requests yet" /> : (
            <Table hide={{ sm: [3], md: [4] }}>
              <thead><tr><Th>Type</Th><Th>Dates</Th><Th align="right">Days</Th><Th>Reason</Th><Th>Status</Th><Th /></tr></thead>
              <tbody>
                {list.data.results.map((l) => (
                  <Tr key={l.id}>
                    <Td className="font-medium">{LEAVE_TYPE[l.leave_type]}</Td>
                    <Td className="whitespace-nowrap">{fmtDate(l.start_date, "d MMM")}{l.end_date !== l.start_date && ` – ${fmtDate(l.end_date, "d MMM yyyy")}`}</Td>
                    <Td align="right">{Number(l.days)}</Td>
                    <Td className="max-w-64 truncate text-muted">{l.reason}</Td>
                    <Td>
                      <Badge tone={LEAVE_STATUS[l.status].tone}>{LEAVE_STATUS[l.status].label}</Badge>
                      {l.review_note && <p className="mt-0.5 max-w-48 truncate text-[12px] text-muted" title={l.review_note}>{l.reviewer?.full_name}: {l.review_note}</p>}
                    </Td>
                    <Td align="right">{l.can_cancel && <Button size="sm" variant="ghost" onClick={() => setCancelling(l)}>Cancel</Button>}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          )}
        </div>
      </section>
      <ConfirmDialog open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title="Cancel this leave request?" confirmLabel="Cancel request" danger
        loading={cancel.isPending} onConfirm={() => cancelling && cancel.mutate(cancelling.id)} />
    </div>
  );
}

function TeamLeave() {
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["leave", "team", status], queryFn: () => api.get<Paginated<LeaveRequest>>("/leave", { scope: "team", status, page_size: 200, ordering: "-start_date" }) });
  return (
    <div className="-mt-3 flex flex-col gap-2">
      <FilterSelect label="Status" value={status} onChange={setStatus} className="self-start">
        <option value="">All statuses</option>
        {Object.entries(LEAVE_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
      </FilterSelect>
      <div>
        {!q.data ? <Skeleton className="h-40" /> : q.data.results.length === 0 ? <EmptyState icon={<AirplaneTiltIcon />} title="No leave requests" /> : (
          <Table hide={{ sm: [4], md: [2, 6] }}>
            <thead><tr><Th>Person</Th><Th>Type</Th><Th>Dates</Th><Th align="right">Days</Th><Th>Status</Th><Th>Reviewed by</Th></tr></thead>
            <tbody>
              {q.data.results.map((l) => (
                <Tr key={l.id}>
                  <Td><span className="flex items-center gap-2"><Avatar user={l.user} size="sm" /><span className="font-medium">{l.user.full_name}</span></span></Td>
                  <Td>{LEAVE_TYPE[l.leave_type]}</Td>
                  <Td className="whitespace-nowrap">{fmtDate(l.start_date, "d MMM")}{l.end_date !== l.start_date && ` – ${fmtDate(l.end_date, "d MMM yyyy")}`}</Td>
                  <Td align="right">{Number(l.days)}</Td>
                  <Td><Badge tone={LEAVE_STATUS[l.status].tone}>{LEAVE_STATUS[l.status].label}</Badge></Td>
                  <Td className="text-muted">{l.reviewer?.full_name ?? "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
    </div>
  );
}

function RequestDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const balance = useBalance();
  const today = isoDate(new Date());
  const [f, setF] = useState({ leave_type: "ANNUAL" as LeaveType, start_date: today, end_date: today, half_day: false, reason: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const days = f.half_day ? 0.5 : countWeekdays(f.start_date, f.end_date);
  const bal = balance.data?.find((b) => b.type === f.leave_type);
  const save = useMutation({
    mutationFn: () => api.post("/leave", f),
    meta: { form: true },
    onSuccess: () => {
      toast.success("Leave requested — your approver has been notified");
      qc.invalidateQueries({ queryKey: ["leave"] });
      onOpenChange(false);
      setF({ leave_type: "ANNUAL", start_date: today, end_date: today, half_day: false, reason: "" });
    },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });
  return (
    <Dialog open={open} onOpenChange={(o) => { setErrors({}); onOpenChange(o); }} title="Request leave"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="leave-form" loading={save.isPending}>Submit request</Button></>}>
      <form id="leave-form" className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Leave type" error={errors.leave_type} hint={bal && bal.remaining != null ? `${bal.remaining} day(s) available` : undefined}>
          <Select value={f.leave_type} onChange={(e) => setF({ ...f, leave_type: e.target.value as LeaveType })}>
            {Object.entries(LEAVE_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="From" error={errors.start_date}>
            <Input type="date" value={f.start_date} min={today} onChange={(e) => setF({ ...f, start_date: e.target.value, end_date: e.target.value > f.end_date ? e.target.value : f.end_date })} />
          </Field>
          <Field label="To" error={errors.end_date}>
            <Input type="date" value={f.end_date} min={f.start_date} disabled={f.half_day} onChange={(e) => setF({ ...f, end_date: e.target.value })} />
          </Field>
        </div>
        <label className="flex items-center gap-2 text-[14px]">
          <Checkbox checked={f.half_day} onChange={(e) => setF({ ...f, half_day: e.target.checked, end_date: f.start_date })} /> Half day
        </label>
        {errors.half_day && <p className="-mt-2 text-[12px] text-danger-fg">{errors.half_day}</p>}
        <Field label="Reason" required error={errors.reason}>
          <Textarea value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} rows={3} placeholder="Family function, medical appointment…" />
        </Field>
        <p className="rounded-md bg-callout px-3 py-2 text-[14px] text-muted">
          {days > 0 ? <>This request uses <b className="font-semibold text-foreground">{days} working day{days === 1 ? "" : "s"}</b>.</> : "Pick a range that includes a working day."}
        </p>
      </form>
    </Dialog>
  );
}

function countWeekdays(from: string, to: string) {
  let n = 0;
  for (let d = toDate(from); d <= toDate(to); d = addDays(d, 1)) if (d.getDay() % 6 !== 0) n++;
  return n;
}
