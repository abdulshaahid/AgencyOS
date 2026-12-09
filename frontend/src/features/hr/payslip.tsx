"use client";

import { useQuery } from "@tanstack/react-query";
import { DownloadSimpleIcon } from "@phosphor-icons/react";
import { api, downloadUrl } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { Form16, Payslip } from "@/lib/hr";
import { RUN_STATUS } from "@/lib/hr";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/dialog";
import { EmptyState, Prop, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { Money } from "@/features/finance/ui";

export function PayslipTable({ rows, onOpen, showPerson }: { rows: Payslip[]; onOpen: (id: number) => void; showPerson?: boolean }) {
  return (
    <Table hide={{ sm: showPerson ? [2, 3, 4] : [1, 2, 3] }}>
      <thead><tr>{showPerson && <Th>Person</Th>}<Th>Month</Th><Th align="right">Paid days</Th><Th align="right">Gross</Th><Th align="right">Deductions</Th><Th align="right">Net pay</Th>{!showPerson && <Th>Status</Th>}</tr></thead>
      <tbody>
        {rows.map((p) => (
          <Tr key={p.id} onClick={() => onOpen(p.id)}>
            {showPerson && <Td className="font-medium">{p.person.name}<div className="text-[12px] font-normal text-subtle">{p.department_name ?? p.person.department ?? ""}</div></Td>}
            <Td className={showPerson ? "text-muted" : "font-medium"}>{fmtDate(p.month, "MMM yyyy")}</Td>
            <Td align="right" className="text-muted tabular">{Number(p.paid_days)}/{p.days_in_month}</Td>
            <Td align="right"><Money value={p.gross} decimals={0} /></Td>
            <Td align="right" className="text-muted"><Money value={p.total_deductions} decimals={0} /></Td>
            <Td align="right"><Money value={p.net_pay} decimals={0} strong /></Td>
            {!showPerson && <Td><Badge tone={RUN_STATUS[p.run_status].tone}>{RUN_STATUS[p.run_status].label}</Badge></Td>}
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

/** Side peek with one payslip and its PDF. */
export function PayslipSheet({ id, onClose }: { id: number | null; onClose: () => void }) {
  const q = useQuery({ queryKey: ["payslip", id], queryFn: () => api.get<Payslip>(`/payroll/payslips/${id}`), enabled: !!id });
  const p = q.data;
  const line = (label: string, v: string, neg = false) => Number(v) ? <><dt className="text-muted">{label}</dt><dd className="text-right"><Money value={neg ? -Number(v) : v} /></dd></> : null;
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && onClose()} label="Payslip">
      {!p ? <Skeleton className="m-6 h-64" /> : (
        <div className="overflow-y-auto p-6 scrollbar-thin">
          <h2 className="text-[24px] font-bold">{fmtDate(p.month, "MMMM yyyy")}</h2>
          <p className="mt-1 text-muted">{p.person.name} · {p.number}</p>
          <div className="mt-4"><a href={downloadUrl(`/payroll/payslips/${p.id}/pdf`)}><Button><DownloadSimpleIcon /> Download PDF</Button></a></div>
          <div className="mt-5 grid grid-cols-2 gap-3 text-[14px]">
            <Prop label="Days in month">{p.days_in_month}</Prop><Prop label="Paid days">{Number(p.paid_days)}</Prop>
            <Prop label="Loss of pay">{Number(p.lop_days)} days</Prop><Prop label="Department">{p.department_name ?? "—"}</Prop>
          </div>
          <h3 className="mt-6 mb-2 text-[14px] font-semibold">Earnings</h3>
          <dl className="grid grid-cols-2 gap-y-1.5 text-[14px]">
            {line("Basic", p.basic)}{line("HRA", p.hra)}{line("Special allowance", p.special_allowance)}{line("Other allowances", p.other_allowances)}
            <dt className="font-semibold">Gross</dt><dd className="text-right"><Money value={p.gross} strong /></dd>
          </dl>
          <h3 className="mt-6 mb-2 text-[14px] font-semibold">Deductions</h3>
          <dl className="grid grid-cols-2 gap-y-1.5 text-[14px]">
            {line("Provident fund", p.pf_employee, true)}{line("ESI", p.esi_employee, true)}{line("Professional tax", p.professional_tax, true)}
            {line("Income tax (TDS)", p.tds, true)}{line("Other", p.other_deductions, true)}
            <dt className="font-semibold">Total</dt><dd className="text-right"><Money value={-Number(p.total_deductions)} strong /></dd>
          </dl>
          <div className="mt-6 flex items-baseline justify-between rounded-lg bg-hover px-4 py-3">
            <span className="font-semibold">Net pay</span><Money value={p.net_pay} strong className="text-[20px]" />
          </div>
          {(Number(p.pf_employer) > 0 || Number(p.esi_employer) > 0) && (
            <p className="mt-3 text-[13px] text-subtle">The company also pays <Money value={Number(p.pf_employer) + Number(p.esi_employer)} /> towards PF and ESI.</p>
          )}
        </div>
      )}
    </Sheet>
  );
}

/** Form 16 Part B style summary for one financial year. */
export function Form16View({ userId, fy }: { userId: number; fy: string }) {
  const q = useQuery({ queryKey: ["form16", userId, fy], queryFn: () => api.get<Form16>(`/hr/employees/${userId}/form16`, { fy }) });
  if (q.isError) return <EmptyState title="Not available" description="You may not see this person's salary." />;
  const f = q.data;
  if (!f) return <Skeleton className="h-64" />;
  if (f.months.length === 0) return <EmptyState title={`No approved payslips in ${f.financial_year}`} />;
  const row = (label: string, v: string, strong = false) => <><dt className={strong ? "font-semibold" : "text-muted"}>{label}</dt><dd className="text-right"><Money value={v} strong={strong} /></dd></>;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
      <Table>
        <thead><tr><Th>Month</Th><Th align="right">Gross</Th><Th align="right">PF</Th><Th align="right">PT</Th><Th align="right">TDS</Th></tr></thead>
        <tbody>{f.months.map((m) => <Tr key={m.month}><Td>{fmtDate(m.month, "MMM yyyy")}</Td><Td align="right"><Money value={m.gross} /></Td><Td align="right" className="text-muted"><Money value={m.pf} /></Td><Td align="right" className="text-muted"><Money value={m.professional_tax} /></Td><Td align="right"><Money value={m.tds} /></Td></Tr>)}</tbody>
      </Table>
      <div>
        <p className="mb-3 text-[13px] text-muted">FY {f.financial_year} · AY {f.assessment_year} · {f.employee.regime === "OLD" ? "Old" : "New"} regime{f.employee.pan_last4 && ` · PAN ••••${f.employee.pan_last4}`}</p>
        <dl className="grid grid-cols-2 gap-y-1.5 text-[14px]">
          {row("Gross salary", f.gross_salary)}{row("Standard deduction", `-${f.standard_deduction}`)}{row("Professional tax", `-${f.professional_tax}`)}
          {Number(f.section_80c) > 0 && row("Section 80C (PF)", `-${f.section_80c}`)}
          {row("Taxable income", f.taxable_income, true)}{row("Tax on income", f.tax_on_income)}
          {Number(f.rebate_87a) > 0 && row("Rebate u/s 87A", `-${f.rebate_87a}`)}{row("Cess", f.cess)}
          {row("Tax payable", f.tax_payable, true)}{row("TDS deducted", f.tds_deducted)}
          {row(Number(f.balance) >= 0 ? "Still to deduct" : "Deducted in excess", String(Math.abs(Number(f.balance))), true)}
        </dl>
        <p className="mt-3 text-[12px] text-subtle">Projected from approved payslips. The certificate issued from TRACES is the legal Form 16.</p>
      </div>
    </div>
  );
}
