"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CoinsIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useOnChange } from "@/lib/hooks";
import { type PayrollRun, RUN_STATUS } from "@/lib/hr";
import { useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input } from "@/components/ui/input";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf, type Errors } from "@/features/it/common";
import { Money } from "@/features/finance/ui";
import { PayrollTabs } from "@/features/hr/ui";

export default function PayrollPage() {
  const me = useMe();
  const router = useRouter();
  const staff = me.capabilities.view_payroll;
  useEffect(() => { if (!staff) router.replace("/payroll/payslips"); }, [staff, router]);
  return staff ? <Runs /> : <Skeleton className="h-64" />;
}

function lastMonth() {
  const d = new Date();
  d.setDate(1);
  d.setMonth(d.getMonth() - 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

function Runs() {
  const me = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [creating, setCreating] = useState(false);
  const [month, setMonth] = useState(lastMonth());
  const [key, setKey] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const [skipped, setSkipped] = useState<string[]>([]);
  useOnChange(creating, () => { if (creating) { setMonth(lastMonth()); setKey(crypto.randomUUID()); setErrors({}); } });
  const q = useQuery({ queryKey: ["payroll-runs", year], queryFn: () => api.get<Paginated<PayrollRun>>("/payroll/runs", { year, page_size: 24 }) });
  const create = useMutation({
    mutationFn: () => api.post<PayrollRun>("/payroll/runs", { month: `${month}-01` }, { idempotencyKey: key }),
    meta: { form: true },
    onSuccess: (r) => {
      qc.invalidateQueries({ queryKey: ["payroll-runs"] });
      setCreating(false);
      setSkipped(r.skipped ?? []);
      toast.success(`Payroll prepared for ${fmtDate(r.month, "MMMM yyyy")}`);
      router.push(`/payroll/${r.id}`);
    },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const rows = q.data?.results ?? [];
  const y = new Date().getFullYear();
  return (
    <div>
      <PageHeader icon={<CoinsIcon />} title="Payroll" description="Monthly runs from salary structures and attendance. Approved runs post salaries to the ledger; paying them clears the salary payable."
        actions={me.capabilities.run_payroll && <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> Run payroll</Button>}>
        <PayrollTabs />
      </PageHeader>
      {skipped.length > 0 && <Callout tone="yellow" className="mb-3">Left out of the last run: {skipped.join(", ")}.</Callout>}
      <ViewBar className="mb-3"><FilterSelect label="Year" value={year} onChange={setYear}>{[y, y - 1, y - 2].map((v) => <option key={v} value={v}>{v}</option>)}</FilterSelect></ViewBar>
      {q.isError ? <EmptyState title="Couldn't load payroll" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-48" /> : rows.length === 0 ? (
        <EmptyState icon={<CoinsIcon />} title={`No payroll runs in ${year}`} />
      ) : (
        <Table hide={{ sm: [2, 4, 5] }}>
          <thead><tr><Th>Month</Th><Th align="right">People</Th><Th align="right">Gross</Th><Th align="right">Deductions</Th><Th align="right">Employer cost</Th><Th align="right">Net pay</Th><Th>Status</Th></tr></thead>
          <tbody>{rows.map((r) => (
            <Tr key={r.id} onClick={() => router.push(`/payroll/${r.id}`)}>
              <Td className="font-medium">{fmtDate(r.month, "MMMM yyyy")}</Td>
              <Td align="right" className="tabular">{r.employees}</Td>
              <Td align="right"><Money value={r.gross} decimals={0} /></Td>
              <Td align="right" className="text-muted"><Money value={r.deductions} decimals={0} /></Td>
              <Td align="right" className="text-muted"><Money value={r.employer_cost} decimals={0} /></Td>
              <Td align="right"><Money value={r.net} decimals={0} strong /></Td>
              <Td><Badge tone={RUN_STATUS[r.status].tone}>{RUN_STATUS[r.status].label}</Badge></Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <Dialog open={creating} onOpenChange={setCreating} title="Run payroll" description="Computes payslips for everyone with an approved salary, using attendance and leave for loss of pay." size="sm"
        footer={<><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button><Button variant="primary" loading={create.isPending} onClick={() => create.mutate()}>Prepare</Button></>}>
        <Field label="Month" error={errors.month ?? errors.detail}><Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></Field>
      </Dialog>
    </div>
  );
}
