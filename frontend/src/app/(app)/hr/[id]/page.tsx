"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PencilSimpleIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { EMPLOYEE_STATUS, type Employee, type Payslip, RATING, REVIEW_STATUS, type Review, type SalaryStructure, STRUCTURE_STATUS } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, FilterSelect, Prop, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { DocumentsPanel } from "@/features/documents/checklist";
import { Money, fyLabel } from "@/features/finance/ui";
import { STATES } from "@/features/finance/dialogs";
import { Form16View, PayslipSheet, PayslipTable } from "@/features/hr/payslip";
import { ProfileDialog, ReviewDialog, SalaryDialog, SeparationDialog } from "@/features/hr/ui";
import { useRouteParam } from "@/lib/route-param";

export default function EmployeePage() {
  return <Suspense fallback={<Skeleton className="h-64" />}><EmployeeDetail /></Suspense>;
}

function EmployeeDetail() {
  const id = useRouteParam();
  const userId = Number(id);
  const me = useMe();
  const qc = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = params.get("tab") ?? "profile";
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [separating, setSeparating] = useState(false);
  const q = useQuery({ queryKey: ["hr-employee", userId], queryFn: () => api.get<Employee>(`/hr/employees/${userId}`) });
  const confirm = useMutation({
    mutationFn: () => api.post(`/hr/employees/${userId}/confirm`),
    onSuccess: () => { toast.success("Confirmed"); setConfirming(false); qc.invalidateQueries({ queryKey: ["hr-employee"] }); qc.invalidateQueries({ queryKey: ["hr-employees"] }); },
  });
  if (q.isError) return <EmptyState title="Couldn't open this record" description={errorMessage(q.error)} />;
  const e = q.data;
  if (!e) return <Skeleton className="h-64" />;
  const self = userId === me.id;
  const seesSalary = self || !!me.fields_access["people.salary"];
  const tabs = [
    { value: "profile", label: "Profile" },
    ...(seesSalary ? [{ value: "salary", label: "Salary" }] : []),
    { value: "documents", label: "Documents" },
    { value: "reviews", label: "Reviews" },
    ...(me.features.payroll && seesSalary ? [{ value: "payslips", label: "Payslips" }, { value: "tax", label: "Tax (Form 16)" }] : []),
  ];
  const setTab = (v: string) => router.replace(`${pathname}?tab=${v}`);
  const st = EMPLOYEE_STATUS[e.status];
  return (
    <div>
      <Crumb label={e.person.name} />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[32px] leading-[1.2] font-bold sm:text-[40px]">{e.person.name}</h1>
          <p className="mt-1.5 text-muted">{[e.person.job_title, e.person.department, e.person.employee_code].filter(Boolean).join(" · ")} <Badge tone={st.tone} className="ml-1 align-middle">{st.label}</Badge></p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {e.can_edit && e.status === "PROBATION" && !self && <Button onClick={() => setConfirming(true)}>Confirm employment</Button>}
          {(self || (e.can_edit && hasPermission(me, "hr.create"))) && ["PROBATION", "CONFIRMED"].includes(e.status) && <Button onClick={() => setSeparating(true)}>{self ? "Resign" : "Start separation"}</Button>}
          {e.can_edit && <Button variant="primary" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>}
        </div>
      </div>
      <Tabs value={tab} onValueChange={setTab} items={tabs} className="mb-5" />
      {tab === "profile" && <Profile e={e} />}
      {tab === "salary" && seesSalary && <Salary userId={userId} self={self} />}
      {tab === "documents" && <DocumentsPanel base={`/hr/employees/${userId}`} entity="hr.document" canEdit={e.can_edit} />}
      {tab === "reviews" && <Reviews userId={userId} self={self} />}
      {tab === "payslips" && <Payslips userId={userId} />}
      {tab === "tax" && <Tax userId={userId} />}
      <ProfileDialog open={editing} onOpenChange={setEditing} employee={e} />
      <SeparationDialog open={separating} onOpenChange={setSeparating} employeeId={userId} />
      <ConfirmDialog open={confirming} onOpenChange={setConfirming} title={`Confirm ${e.person.name}?`} description="Ends probation from today." confirmLabel="Confirm" loading={confirm.isPending} onConfirm={() => confirm.mutate()} />
    </div>
  );
}

function Profile({ e }: { e: Employee }) {
  const hidden = <span className="text-subtle">Hidden</span>;
  const v = (x: string | number | null | undefined, fallback = "—") => (x === null ? hidden : x === undefined || x === "" ? fallback : x);
  return (
    <div className="grid gap-8 lg:grid-cols-2">
      <Group title="Employment">
        <Prop label="Joined">{e.joined_on ? fmtDate(e.joined_on) : "—"}</Prop>
        <Prop label="Probation ends">{e.probation_end ? fmtDate(e.probation_end) : "—"}</Prop>
        <Prop label="Confirmed on">{e.confirmed_on ? fmtDate(e.confirmed_on) : "—"}</Prop>
        <Prop label="Notice period">{e.notice_days} days</Prop>
        <Prop label="Shift">{e.shift ? `${e.shift.name} · ${e.shift.start_time.slice(0, 5)}–${e.shift.end_time.slice(0, 5)}` : "Default"}</Prop>
        {e.last_working_day && <Prop label="Last working day">{fmtDate(e.last_working_day)}</Prop>}
      </Group>
      <Group title="Personal">
        <Prop label="Date of birth">{e.date_of_birth === null ? hidden : e.date_of_birth ? fmtDate(e.date_of_birth) : "—"}</Prop>
        <Prop label="Gender">{e.gender || "—"}</Prop>
        <Prop label="Personal email">{v(e.personal_email)}</Prop>
        <Prop label="Emergency contact">{v(e.emergency_contact)}</Prop>
        <Prop label="Address" className="col-span-2">{v(e.address)}</Prop>
      </Group>
      <Group title="Statutory">
        <Prop label="PAN">{e.pan_last4 === null ? hidden : e.pan_last4 ? `••••••${e.pan_last4}` : "Not on file"}</Prop>
        <Prop label="UAN">{v(e.uan, "Not on file")}</Prop>
        <Prop label="ESI number">{v(e.esi_number, "Not on file")}</Prop>
        <Prop label="Professional tax">{e.pt_state === null ? hidden : STATES[e.pt_state] ?? e.pt_state}</Prop>
        <Prop label="Tax regime">{e.tax_regime === null ? hidden : e.tax_regime === "OLD" ? "Old regime" : "New regime"}</Prop>
      </Group>
      <Group title="Salary account">
        <Prop label="Bank">{v(e.bank_name, "Not on file")}</Prop>
        <Prop label="Account">{e.bank_account_last4 === null ? hidden : e.bank_account_last4 ? `••••${e.bank_account_last4}` : "Not on file"}</Prop>
        <Prop label="IFSC">{v(e.bank_ifsc, "—")}</Prop>
      </Group>
    </div>
  );
}

function Group({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section>
      <h2 className="mb-3 text-[16px] font-semibold">{title}</h2>
      <div className="grid gap-1 text-[14px]">{children}</div>
    </section>
  );
}

function Salary({ userId, self }: { userId: number; self: boolean }) {
  const qc = useQueryClient();
  const me = useMe();
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<SalaryStructure | null>(null);
  const q = useQuery({ queryKey: ["hr-salary", userId], queryFn: () => api.get<{ current: SalaryStructure | null; results: SalaryStructure[] }>(`/hr/employees/${userId}/salary`) });
  const canSet = !self && hasPermission(me, "payroll.create") && me.fields_access["people.salary"] === "edit";
  const done = (msg: string) => () => { toast.success(msg); setDeleting(null); qc.invalidateQueries({ queryKey: ["hr-salary", userId] }); };
  const submit = useMutation({ mutationFn: (id: number) => api.post(`/hr/salaries/${id}/submit`), onSuccess: done("Sent for approval") });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/hr/salaries/${id}`), onSuccess: done("Draft deleted") });
  if (q.isError) return <EmptyState title="Not available" description={errorMessage(q.error)} />;
  if (!q.data) return <Skeleton className="h-48" />;
  const c = q.data.current;
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        {c ? (
          <div className="flex flex-wrap gap-8">
            <Prop label="Monthly gross"><Money value={c.gross} strong decimals={0} /></Prop>
            <Prop label="Annual CTC"><Money value={c.annual_ctc} decimals={0} /></Prop>
            <Prop label="Since">{fmtDate(c.effective_from)}</Prop>
            <Prop label="Contributions">{[c.pf_enabled && "PF", c.esi_enabled && "ESI"].filter(Boolean).join(", ") || "None"}</Prop>
          </div>
        ) : <Callout tone="yellow">No approved salary yet, so this person is left out of payroll.</Callout>}
        {canSet && <Button variant="primary" onClick={() => setAdding(true)}><PlusIcon /> New structure</Button>}
      </div>
      {q.data.results.length > 0 && (
        <Table hide={{ sm: [3, 4, 5] }}>
          <thead><tr><Th>Effective</Th><Th align="right">Gross</Th><Th align="right">Basic</Th><Th align="right">HRA</Th><Th align="right">Special</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>
            {q.data.results.map((s) => (
              <Tr key={s.id}>
                <Td>{fmtDate(s.effective_from)}{s.note && <div className="text-[12px] text-subtle">{s.note}</div>}</Td>
                <Td align="right"><Money value={s.gross} decimals={0} strong /></Td>
                <Td align="right" className="text-muted"><Money value={s.basic} decimals={0} /></Td>
                <Td align="right" className="text-muted"><Money value={s.hra} decimals={0} /></Td>
                <Td align="right" className="text-muted"><Money value={s.special_allowance} decimals={0} /></Td>
                <Td><Badge tone={STRUCTURE_STATUS[s.status].tone}>{STRUCTURE_STATUS[s.status].label}</Badge></Td>
                <Td align="right">
                  {canSet && s.status === "DRAFT" && <div className="flex justify-end gap-1"><Button size="sm" onClick={() => submit.mutate(s.id)} loading={submit.isPending && submit.variables === s.id}>Send for approval</Button><Button size="sm" variant="ghost" onClick={() => setDeleting(s)}>Delete</Button></div>}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <SalaryDialog open={adding} onOpenChange={setAdding} userId={userId} current={c} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title="Delete this draft?" danger confirmLabel="Delete" loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}

function Reviews({ userId, self }: { userId: number; self: boolean }) {
  const [writing, setWriting] = useState(false);
  const q = useQuery({ queryKey: ["hr-reviews", "employee", userId], queryFn: () => api.get<Paginated<Review>>("/hr/reviews", { employee: userId, page_size: 100 }) });
  const rows = q.data?.results ?? [];
  return (
    <div>
      {!self && <div className="mb-3 flex justify-end"><Button onClick={() => setWriting(true)}><PlusIcon /> Write review</Button></div>}
      {!q.data ? <Skeleton className="h-32" /> : rows.length === 0 ? <EmptyState title="No reviews yet" /> : (
        <Table hide={{ sm: [3] }}>
          <thead><tr><Th>Period</Th><Th>Rating</Th><Th>Reviewer</Th><Th>Status</Th></tr></thead>
          <tbody>{rows.map((r) => (
            <Tr key={r.id}>
              <Td className="font-medium">{r.period}<div className="text-[12px] font-normal text-subtle">{fmtDate(r.period_start, "MMM yy")} – {fmtDate(r.period_end, "MMM yy")}</div></Td>
              <Td>{r.rating} · {RATING[r.rating]}</Td><Td className="text-muted">{r.reviewer?.name ?? "—"}</Td>
              <Td><Badge tone={REVIEW_STATUS[r.status].tone}>{REVIEW_STATUS[r.status].label}</Badge></Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <p className="mt-3 text-[13px] text-subtle">Open the full review from <Link className="underline" href="/hr/reviews">Reviews</Link>.</p>
      <ReviewDialog open={writing} onOpenChange={setWriting} employeeId={userId} />
    </div>
  );
}

function Payslips({ userId }: { userId: number }) {
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [open, setOpen] = useState<number | null>(null);
  const q = useQuery({ queryKey: ["payslips", "employee", userId, year], queryFn: () => api.get<Paginated<Payslip>>("/payroll/payslips", { employee: userId, year, page_size: 24 }) });
  const rows = q.data?.results ?? [];
  const y = new Date().getFullYear();
  return (
    <div>
      <div className="mb-3"><FilterSelect label="Year" value={year} onChange={setYear}>{[y, y - 1, y - 2].map((v) => <option key={v} value={v}>{v}</option>)}</FilterSelect></div>
      {q.isError ? <EmptyState title="Not available" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-32" /> : rows.length === 0 ? <EmptyState title={`No payslips in ${year}`} /> : <PayslipTable rows={rows} onOpen={setOpen} />}
      <PayslipSheet id={open} onClose={() => setOpen(null)} />
    </div>
  );
}

function Tax({ userId }: { userId: number }) {
  const [fy, setFy] = useState(fyLabel());
  return (
    <div>
      <div className="mb-4 flex items-center gap-2 text-[14px]"><span className="text-muted">Financial year</span><Input className="w-28" value={fy} onChange={(e) => setFy(e.target.value)} placeholder="2026-27" /></div>
      {/^\d{4}-\d{2}$/.test(fy) ? <Form16View userId={userId} fy={fy} /> : <p className="text-[14px] text-muted">Use the form 2026-27.</p>}
    </div>
  );
}
