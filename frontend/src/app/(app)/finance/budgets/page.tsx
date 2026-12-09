"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChartPieSliceIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useDepartments, useOnChange } from "@/lib/hooks";
import type { Budget } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf, type Errors } from "@/features/it/common";
import { AccountSelect, FinanceTabs, Money, fyLabel } from "@/features/finance/ui";

export default function BudgetsPage() {
  return <RequireCapability cap="view_finance"><Budgets /></RequireCapability>;
}

function Budgets() {
  const qc = useQueryClient();
  const [fy, setFy] = useState(fyLabel());
  const [editing, setEditing] = useState<Budget | "new" | null>(null);
  const canEdit = usePermission("finance.edit");
  const q = useQuery({ queryKey: ["fin-budgets", fy], queryFn: () => api.get<Budget[]>("/finance/budgets", { fy }) });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/finance/budgets/${id}`), onSuccess: () => { toast.success("Budget removed"); qc.invalidateQueries({ queryKey: ["fin-budgets"] }); } });
  const rows = q.data ?? [];
  const thisYear = Number(fyLabel().slice(0, 4));
  return (
    <div>
      <PageHeader icon={<ChartPieSliceIcon />} title="Budgets" description="Annual budgets by account and department, spread across the twelve months. Compare them in Statements → Budget vs actual."
        actions={canEdit ? <Button variant="primary" onClick={() => setEditing("new")}><PlusIcon /> New budget line</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Year" value={fy} onChange={setFy}>
          {[thisYear + 1, thisYear, thisYear - 1].map((y) => { const l = `${y}-${String((y + 1) % 100).padStart(2, "0")}`; return <option key={l} value={l}>FY {l}</option>; })}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load budgets" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<ChartPieSliceIcon />} title={`No budget for FY ${fy}`} />
      ) : (
        <Table hide={{ sm: [4] }}>
          <thead><tr><Th>Account</Th><Th>Department</Th><Th align="right">Annual</Th><Th align="right">Per month</Th><Th /></tr></thead>
          <tbody>
            {rows.map((b) => (
              <Tr key={b.id}>
                <Td className="font-medium">{b.account.name}<div className="text-[12px] text-subtle">{b.account.code}{b.notes && ` · ${b.notes}`}</div></Td>
                <Td className="text-muted">{b.department?.name ?? "Company"}{b.business_unit && ` · ${b.business_unit.name}`}</Td>
                <Td align="right"><Money value={b.amount} decimals={0} /></Td>
                <Td align="right" className="text-muted"><Money value={Number(b.amount) / 12} decimals={0} /></Td>
                <Td align="right">{canEdit && <><Button variant="ghost" size="sm" onClick={() => setEditing(b)}>Edit</Button><Button variant="ghost" size="sm" onClick={() => del.mutate(b.id)}>Remove</Button></>}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <BudgetDialog value={editing} fy={fy} onClose={() => setEditing(null)} />
    </div>
  );
}

function BudgetDialog({ value, fy, onClose }: { value: Budget | "new" | null; fy: string; onClose: () => void }) {
  const qc = useQueryClient();
  const depts = useDepartments();
  const b = value && value !== "new" ? value : null;
  const [f, setF] = useState({ account_id: null as number | null, department_id: "", amount: "", notes: "" });
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(value, () => {
    setErrors({});
    setF(b ? { account_id: b.account.id, department_id: b.department ? String(b.department.id) : "", amount: String(Number(b.amount)), notes: b.notes } : { account_id: null, department_id: "", amount: "", notes: "" });
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { financial_year: fy, account_id: f.account_id, department_id: f.department_id ? Number(f.department_id) : null, amount: f.amount, notes: f.notes };
      return b ? api.put(`/finance/budgets/${b.id}`, body) : api.post("/finance/budgets", body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success("Budget saved"); qc.invalidateQueries({ queryKey: ["fin-budgets"] }); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={!!value} onOpenChange={(o) => !o && onClose()} size="sm" title={b ? "Edit budget" : `New budget line · FY ${fy}`} description="The annual amount is split evenly over the twelve months."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" type="submit" form="bud-form" loading={save.isPending}>Save</Button></>}>
      <form id="bud-form" className="grid gap-3" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {errors.detail && <p className="text-[13px] text-danger-fg">{errors.detail}</p>}
        <Field label="Account" required error={errors.account_id}><AccountSelect types={["INCOME", "EXPENSE"]} value={f.account_id} onChange={(v) => setF({ ...f, account_id: v })} /></Field>
        <Field label="Department" error={errors.department_id}>
          <Select value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value })}><option value="">My department</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select>
        </Field>
        <Field label="Annual amount" required error={errors.amount ?? errors.months}><Input inputMode="decimal" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></Field>
        <Field label="Notes" error={errors.notes}><Input value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} /></Field>
      </form>
    </Dialog>
  );
}
