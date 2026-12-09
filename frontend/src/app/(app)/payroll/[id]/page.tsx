"use client";

import { useState } from "react";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, isoDate } from "@/lib/format";
import { useOnChange } from "@/lib/hooks";
import { type PayrollRun, type Payslip, RUN_STATUS, type Statutory } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import { Crumb } from "@/components/shell/app-shell";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout, StatCard } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, Prop, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf, type Errors } from "@/features/it/common";
import { AccountSelect, Money } from "@/features/finance/ui";
import { PayslipSheet, PayslipTable } from "@/features/hr/payslip";
import { formatINR } from "@/lib/format";

export default function RunPage() {
  return <RequireCapability cap="view_payroll"><Run /></RequireCapability>;
}

function Run() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const qc = useQueryClient();
  const [open, setOpen] = useState<number | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [paying, setPaying] = useState(false);
  const [skipped, setSkipped] = useState<string[] | null>(null);
  const run = useQuery({ queryKey: ["payroll-run", id], queryFn: () => api.get<PayrollRun>(`/payroll/runs/${id}`) });
  const slips = useQuery({ queryKey: ["payroll-run", id, "slips"], queryFn: () => api.get<Payslip[]>(`/payroll/runs/${id}/payslips`) });
  const stat = useQuery({ queryKey: ["payroll-run", id, "statutory"], queryFn: () => api.get<Statutory>(`/payroll/runs/${id}/statutory`) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["payroll-run", id] }); qc.invalidateQueries({ queryKey: ["payroll-runs"] }); };
  const recompute = useMutation({ mutationFn: () => api.post<PayrollRun>(`/payroll/runs/${id}/recompute`), onSuccess: (r) => { toast.success("Recomputed"); setSkipped(r.skipped ?? []); refresh(); } });
  const submit = useMutation({ mutationFn: () => api.post(`/payroll/runs/${id}/submit`), onSuccess: () => { toast.success("Sent for approval"); setSubmitting(false); refresh(); } });
  if (run.isError) return <EmptyState title="Couldn't open this run" description={errorMessage(run.error)} />;
  const r = run.data;
  if (!r) return <Skeleton className="h-64" />;
  const canRun = me.capabilities.run_payroll;
  const canPay = hasPermission(me, "payroll.approve", "all") && hasPermission(me, "finance.create");
  const st = RUN_STATUS[r.status];
  return (
    <div>
      <Crumb label={fmtDate(r.month, "MMMM yyyy")} />
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-[32px] leading-[1.2] font-bold sm:text-[40px]">Payroll · {fmtDate(r.month, "MMMM yyyy")}</h1>
          <p className="mt-1.5 text-muted">{r.employees} people <Badge tone={st.tone} className="ml-1 align-middle">{st.label}</Badge></p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {canRun && ["DRAFT", "REJECTED"].includes(r.status) && <Button loading={recompute.isPending} onClick={() => recompute.mutate()}>Recompute</Button>}
          {canRun && ["DRAFT", "REJECTED"].includes(r.status) && <Button variant="primary" onClick={() => setSubmitting(true)}>Submit for approval</Button>}
          {canPay && r.status === "APPROVED" && <Button variant="primary" onClick={() => setPaying(true)}>Pay salaries</Button>}
        </div>
      </div>
      {skipped && skipped.length > 0 && <Callout tone="yellow" className="mb-4">Left out: {skipped.join(", ")}. They need an approved salary and at least one paid day.</Callout>}
      {r.status === "PENDING" && <Callout tone="blue" className="mb-4">Waiting for approval in Approvals. Once approved the salary expense is posted to the ledger.</Callout>}
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Gross" value={formatINR(r.gross)} /><StatCard label="Deductions" value={formatINR(r.deductions)} />
        <StatCard label="Net pay" value={formatINR(r.net)} /><StatCard label="Employer cost" value={formatINR(r.employer_cost)} hint="Gross plus employer PF and ESI" />
      </div>
      {(r.journal_number || r.paid_on) && (
        <div className="mb-6 grid grid-cols-2 gap-3 text-[14px] sm:grid-cols-4">
          <Prop label="Salary entry">{r.journal_number ?? "—"}</Prop><Prop label="Payment entry">{r.payment_journal_number ?? "—"}</Prop>
          <Prop label="Paid on">{r.paid_on ? fmtDate(r.paid_on) : "—"}</Prop><Prop label="Paid from">{r.pay_from_name ?? "—"}</Prop>
        </div>
      )}
      <h2 className="mb-2 text-[16px] font-semibold">Payslips</h2>
      {!slips.data ? <Skeleton className="h-48" /> : slips.data.length === 0 ? <EmptyState title="No payslips" description="Nobody had an approved salary for this month." /> : <PayslipTable rows={slips.data} onOpen={setOpen} showPerson />}
      {stat.data && (
        <>
          <h2 className="mt-8 mb-2 text-[16px] font-semibold">Statutory dues</h2>
          <Table>
            <thead><tr><Th>Due to</Th><Th align="right">Employee share</Th><Th align="right">Employer share</Th><Th align="right">Total</Th></tr></thead>
            <tbody>
              <Tr><Td>Provident fund (EPFO)</Td><Td align="right"><Money value={stat.data.pf.employee} /></Td><Td align="right"><Money value={stat.data.pf.employer} /></Td><Td align="right"><Money value={Number(stat.data.pf.employee) + Number(stat.data.pf.employer)} strong /></Td></Tr>
              <Tr><Td>ESI (ESIC)</Td><Td align="right"><Money value={stat.data.esi.employee} /></Td><Td align="right"><Money value={stat.data.esi.employer} /></Td><Td align="right"><Money value={Number(stat.data.esi.employee) + Number(stat.data.esi.employer)} strong /></Td></Tr>
              <Tr><Td>Professional tax</Td><Td align="right"><Money value={stat.data.professional_tax} /></Td><Td align="right">—</Td><Td align="right"><Money value={stat.data.professional_tax} strong /></Td></Tr>
              <Tr><Td>Income tax (TDS, 24Q)</Td><Td align="right"><Money value={stat.data.tds} /></Td><Td align="right">—</Td><Td align="right"><Money value={stat.data.tds} strong /></Td></Tr>
            </tbody>
          </Table>
        </>
      )}
      <PayslipSheet id={open} onClose={() => setOpen(null)} />
      <ConfirmDialog open={submitting} onOpenChange={setSubmitting} title="Submit this payroll for approval?" description="Payslips are locked while it's waiting." confirmLabel="Submit" loading={submit.isPending} onConfirm={() => submit.mutate()} />
      <PayDialog open={paying} onOpenChange={setPaying} run={r} onDone={refresh} />
    </div>
  );
}

function PayDialog({ open, onOpenChange, run, onDone }: { open: boolean; onOpenChange: (o: boolean) => void; run: PayrollRun; onDone: () => void }) {
  const [f, setF] = useState({ pay_from: null as number | null, paid_on: isoDate(new Date()), reference: "" });
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open, () => { if (open) { setF({ pay_from: null, paid_on: isoDate(new Date()), reference: "" }); setKey(crypto.randomUUID()); setErrors({}); } });
  const pay = useMutation({
    mutationFn: () => api.post(`/payroll/runs/${run.id}/pay`, f, { idempotencyKey: key }),
    meta: { form: true },
    onSuccess: () => { toast.success("Salaries paid"); onOpenChange(false); onDone(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={`Pay ${formatINR(run.net)} in salaries`} description="Records the bank transfer and clears salary payable." size="sm"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={pay.isPending} onClick={() => pay.mutate()}>Record payment</Button></>}>
      <div className="grid gap-3">
        <Field label="Paid from" required error={errors.pay_from}><AccountSelect value={f.pay_from ?? ""} onChange={(v) => setF((x) => ({ ...x, pay_from: v }))} money /></Field>
        <Field label="Paid on" error={errors.paid_on}><Input type="date" value={f.paid_on} onChange={(e) => setF((x) => ({ ...x, paid_on: e.target.value }))} /></Field>
        <Field label="Bank reference" error={errors.reference}><Input value={f.reference} onChange={(e) => setF((x) => ({ ...x, reference: e.target.value }))} /></Field>
        {errors.detail && <p className="text-[13px] text-danger-fg">{errors.detail}</p>}
      </div>
    </Dialog>
  );
}
