"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DoorOpenIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { SEPARATION_KIND, SEPARATION_STATUS, type Separation } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, Sheet } from "@/components/ui/dialog";
import { Checkbox, Field, Input } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, Prop, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { HrTabs, SeparationDialog } from "@/features/hr/ui";

/** Resignations and exits: notice, clearance checklist, exit interview. */
export default function SeparationsPage() {
  const me = useMe();
  const qc = useQueryClient();
  const [status, setStatus] = useState("REQUESTED,ACCEPTED");
  const [openId, setOpenId] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);
  const [accepting, setAccepting] = useState(false);
  const [lwd, setLwd] = useState("");
  const [completing, setCompleting] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const q = useQuery({ queryKey: ["hr-separations", status], queryFn: () => api.get<Paginated<Separation>>("/hr/separations", { status: status || undefined, page_size: 200 }) });
  const one = useQuery({ queryKey: ["hr-separations", "one", openId], queryFn: () => api.get<Separation>(`/hr/separations/${openId}`), enabled: !!openId });
  const after = (msg: string) => (s: Separation) => {
    toast.success(msg); setAccepting(false); setCompleting(false); setWithdrawing(false);
    qc.setQueryData(["hr-separations", "one", s.id], s);
    qc.invalidateQueries({ queryKey: ["hr-separations", status] }); qc.invalidateQueries({ queryKey: ["hr-employee"] }); qc.invalidateQueries({ queryKey: ["hr-employees"] });
  };
  const accept = useMutation({ mutationFn: (id: number) => api.post<Separation>(`/hr/separations/${id}/accept`, { last_working_day: lwd || null }), onSuccess: after("Accepted") });
  const tick = useMutation({
    mutationFn: ({ id, item, done }: { id: number; item: number; done: boolean }) => api.post<Separation>(`/hr/separations/${id}/clearance/${item}`, { done }),
    onSuccess: (s) => qc.setQueryData(["hr-separations", "one", s.id], s),
  });
  const complete = useMutation({ mutationFn: ({ id, note }: { id: number; note: string }) => api.post<Separation>(`/hr/separations/${id}/complete`, { exit_interview: note }), onSuccess: after("Separation completed") });
  const withdraw = useMutation({ mutationFn: (id: number) => api.post<Separation>(`/hr/separations/${id}/withdraw`), onSuccess: after("Withdrawn") });
  const rows = q.data?.results ?? [];
  const s = one.data;
  const pending = s ? s.clearance.filter((c) => !c.done).length : 0;
  return (
    <div>
      <PageHeader icon={<DoorOpenIcon />} title="Separations" description="Resignations and exits, with the clearance checklist and exit interview."
        actions={<Button variant="primary" onClick={() => setStarting(true)}><PlusIcon /> {hasPermission(me, "hr.create") ? "Start separation" : "Resign"}</Button>}>
        {me.capabilities.view_hr && <HrTabs />}
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="REQUESTED,ACCEPTED">Open</option><option value="">Any status</option>
          {Object.entries(SEPARATION_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load separations" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-40" /> : rows.length === 0 ? <EmptyState icon={<DoorOpenIcon />} title="No separations" /> : (
        <Table hide={{ sm: [1, 2] }}>
          <thead><tr><Th>Person</Th><Th>Kind</Th><Th>Notice given</Th><Th>Last day</Th><Th>Status</Th></tr></thead>
          <tbody>{rows.map((x) => (
            <Tr key={x.id} onClick={() => setOpenId(x.id)}>
              <Td className="font-medium">{x.person.name}<div className="text-[12px] font-normal text-subtle">{x.person.department ?? ""}</div></Td>
              <Td className="text-muted">{SEPARATION_KIND[x.kind] ?? x.kind}</Td><Td className="text-muted">{fmtDate(x.notice_date)}</Td>
              <Td>{x.last_working_day ? fmtDate(x.last_working_day) : "—"}</Td>
              <Td><Badge tone={SEPARATION_STATUS[x.status].tone}>{SEPARATION_STATUS[x.status].label}</Badge></Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <Sheet open={!!openId} onOpenChange={(o) => !o && setOpenId(null)} label="Separation">
        {!s ? <Skeleton className="m-6 h-64" /> : (
          <div className="overflow-y-auto p-6 scrollbar-thin">
            <h2 className="text-[24px] font-bold">{s.person.name}</h2>
            <p className="mt-1 text-muted">{SEPARATION_KIND[s.kind] ?? s.kind} <Badge tone={SEPARATION_STATUS[s.status].tone} className="ml-1 align-middle">{SEPARATION_STATUS[s.status].label}</Badge></p>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {s.can_manage && s.status === "REQUESTED" && <Button variant="primary" onClick={() => { setLwd(s.last_working_day ?? ""); setAccepting(true); }}>Accept</Button>}
              {s.can_manage && s.status === "ACCEPTED" && <Button variant="primary" disabled={pending > 0} onClick={() => setCompleting(true)}>Complete exit{pending > 0 && ` (${pending} to clear)`}</Button>}
              {["REQUESTED", "ACCEPTED"].includes(s.status) && (s.person.id === me.id || s.can_manage) && <Button variant="ghost" onClick={() => setWithdrawing(true)}>Withdraw</Button>}
            </div>
            <div className="mt-5 grid grid-cols-2 gap-3 text-[14px]">
              <Prop label="Notice given">{fmtDate(s.notice_date)}</Prop><Prop label="Last working day">{s.last_working_day ? fmtDate(s.last_working_day) : "—"}</Prop>
              <Prop label="Accepted by">{s.accepted_by ? `${s.accepted_by}, ${fmtDate(s.accepted_at)}` : "—"}</Prop><Prop label="Completed">{s.completed_at ? fmtDate(s.completed_at) : "—"}</Prop>
              {s.reason && <Prop label="Reason" className="col-span-2">{s.reason}</Prop>}
            </div>
            {s.clearance.length > 0 && (
              <section className="mt-6">
                <h3 className="mb-2 text-[14px] font-semibold">Clearance</h3>
                <ul className="divide-y divide-border">
                  {s.clearance.map((c) => (
                    <li key={c.id} className="flex items-start gap-3 py-2 text-[14px]">
                      <Checkbox checked={c.done} disabled={!s.can_manage || s.status !== "ACCEPTED" || tick.isPending} onChange={(e) => tick.mutate({ id: s.id, item: c.id, done: e.target.checked })} className="mt-0.5" />
                      <div className="min-w-0 flex-1">
                        <div className={c.done ? "text-muted line-through" : ""}>{c.item}</div>
                        <div className="text-[12px] text-subtle">{c.area}{c.done_by && ` · ${c.done_by}, ${fmtDate(c.done_at)}`}</div>
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {s.exit_interview && <section className="mt-6"><h3 className="mb-1 text-[14px] font-semibold">Exit interview</h3><p className="text-[14px] whitespace-pre-wrap">{s.exit_interview}</p></section>}
          </div>
        )}
      </Sheet>
      <SeparationDialog open={starting} onOpenChange={setStarting} />
      <Dialog open={accepting} onOpenChange={setAccepting} title="Accept the separation" description="The person moves to serving notice and the clearance checklist starts." size="sm"
        footer={<><Button variant="secondary" onClick={() => setAccepting(false)}>Cancel</Button><Button variant="primary" loading={accept.isPending} onClick={() => s && accept.mutate(s.id)}>Accept</Button></>}>
        <Field label="Last working day" hint="Blank keeps the date from the notice period"><Input type="date" value={lwd} onChange={(e) => setLwd(e.target.value)} /></Field>
      </Dialog>
      <ConfirmDialog open={completing} onOpenChange={setCompleting} title="Complete the exit" noteLabel="Exit interview notes" confirmLabel="Complete" loading={complete.isPending} onConfirm={(note) => s && complete.mutate({ id: s.id, note })} />
      <ConfirmDialog open={withdrawing} onOpenChange={setWithdrawing} title="Withdraw this separation?" description="The person stays employed." confirmLabel="Withdraw" loading={withdraw.isPending} onConfirm={() => s && withdraw.mutate(s.id)} />
    </div>
  );
}
