"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CheckCircleIcon, DownloadSimpleIcon, ScalesIcon, WarningIcon } from "@phosphor-icons/react";
import { api, downloadUrl, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDate, isoDate } from "@/lib/format";
import type { Ageing, BalanceSheet, BudgetVsActual, CashFlow, Collections, Gstr3b, ProfitAndLoss, StatementGroup, TrialBalance } from "@/lib/finance";
import { hasPermission, useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { EmptyState, PageHeader, Segmented, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { FinanceTabs, Money, fyStart } from "@/features/finance/ui";

const REPORTS = {
  "profit-and-loss": { label: "Profit & loss", company: false },
  "balance-sheet": { label: "Balance sheet", company: true },
  "trial-balance": { label: "Trial balance", company: true },
  "cash-flow": { label: "Cash flow", company: false },
  receivables: { label: "Receivables", company: false },
  payables: { label: "Payables", company: true },
  collections: { label: "Collections", company: false },
  "budget-vs-actual": { label: "Budget vs actual", company: false },
  gstr3b: { label: "GSTR-3B", company: true },
} as const;
type Name = keyof typeof REPORTS;

export default function StatementsPage() {
  return <RequireCapability cap="view_finance"><Suspense fallback={<Skeleton className="h-96" />}><Statements /></Suspense></RequireCapability>;
}

function Statements() {
  const me = useMe();
  const params = useSearchParams();
  const company = hasPermission(me, "finance.view", "all");
  const canExport = hasPermission(me, "finance.export");
  const names = (Object.keys(REPORTS) as Name[]).filter((n) => company || !REPORTS[n].company);
  const initial = params.get("r") as Name | null;
  const [name, setName] = useState<Name>(initial && names.includes(initial) ? initial : names[0]);
  const [from, setFrom] = useState(fyStart());
  const [to, setTo] = useState(isoDate(new Date()));
  const [byDept, setByDept] = useState(false);
  const query = { from, to, by: name === "profit-and-loss" && byDept ? "department" : undefined };
  const q = useQuery({ queryKey: ["fin-report", name, query], queryFn: () => api.get<unknown>(`/finance/reports/${name}`, query) });
  return (
    <div>
      <PageHeader icon={<ScalesIcon />} title="Financial statements" description={company ? "Company-wide, straight from the posted ledger." : "Limited to your department."}
        actions={canExport ? <a href={downloadUrl(`/finance/reports/${name}`, { ...query, export: "csv" })}><Button variant="ghost" size="sm"><DownloadSimpleIcon /> CSV</Button></a> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <div className="-mt-2 mb-5 flex flex-col gap-3">
        <Segmented value={name} onChange={setName} options={names.map((n) => ({ value: n, label: REPORTS[n].label }))} />
        <div className="flex flex-wrap items-center gap-2 text-[14px]">
          {!["balance-sheet", "receivables", "payables"].includes(name) && <><Input type="date" className="w-[150px]" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From" /><span className="text-subtle">→</span></>}
          <Input type="date" className="w-[150px]" value={to} onChange={(e) => setTo(e.target.value)} aria-label={["balance-sheet", "receivables", "payables"].includes(name) ? "As of" : "To"} />
          {name === "profit-and-loss" && company && <label className="flex items-center gap-1.5 text-muted"><input type="checkbox" checked={byDept} onChange={(e) => setByDept(e.target.checked)} /> By department</label>}
        </div>
      </div>
      {q.isError ? <EmptyState title="Couldn't run this report" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-96" /> : (
        <Card className="p-1 sm:p-2">
          {name === "profit-and-loss" && <PnL d={q.data as ProfitAndLoss} />}
          {name === "balance-sheet" && <BS d={q.data as BalanceSheet} />}
          {name === "trial-balance" && <TB d={q.data as TrialBalance} />}
          {name === "cash-flow" && <CF d={q.data as CashFlow} />}
          {(name === "receivables" || name === "payables") && <AgeingView d={q.data as Ageing} kind={name} />}
          {name === "collections" && <Coll d={q.data as Collections} />}
          {name === "budget-vs-actual" && <BvA d={q.data as BudgetVsActual} />}
          {name === "gstr3b" && <G3b d={q.data as Gstr3b} />}
        </Card>
      )}
    </div>
  );
}

function Groups({ title, groups, total, depts }: { title: string; groups: StatementGroup[]; total: string; depts?: { id: number; code: string }[] }) {
  return (
    <>
      <Tr><Td colSpan={depts ? depts.length + 2 : 2} className="pt-4 text-[13px] font-semibold tracking-wide text-muted uppercase">{title}</Td></Tr>
      {groups.map((g) => (
        <GroupRows key={g.name} g={g} depts={depts} />
      ))}
      <Tr><Td className="font-semibold">Total {title.toLowerCase()}</Td>{depts?.map((d) => <Td key={d.id} />)}<Td align="right"><Money value={total} strong /></Td></Tr>
    </>
  );
}

function GroupRows({ g, depts }: { g: StatementGroup; depts?: { id: number; code: string }[] }) {
  return (
    <>
      <Tr><Td className="font-medium">{g.name}</Td>{depts?.map((d) => <Td key={d.id} />)}<Td align="right"><Money value={g.total} /></Td></Tr>
      {g.rows.map((r) => (
        <Tr key={`${g.name}-${r.id}`}>
          <Td className="pl-6 text-muted">{r.code && <span className="mr-2 font-mono text-[12px] text-subtle">{r.code}</span>}{r.name}</Td>
          {depts?.map((d) => <Td key={d.id} align="right" className="text-[13px]"><Money value={r.departments?.[String(d.id)] ?? 0} /></Td>)}
          <Td align="right" className="text-muted"><Money value={r.amount} /></Td>
        </Tr>
      ))}
    </>
  );
}

function Balanced({ ok, label }: { ok: boolean; label: string }) {
  return (
    <p className={cn("flex items-center gap-1.5 px-3 py-2 text-[14px]", ok ? "text-[var(--c-green)]" : "text-danger-fg")}>
      {ok ? <CheckCircleIcon weight="fill" /> : <WarningIcon weight="fill" />} {ok ? label : "Doesn't balance: check the ledger"}
    </p>
  );
}

function PnL({ d }: { d: ProfitAndLoss }) {
  const depts = d.departments;
  return (
    <>
      <p className="px-3 pt-2 text-[13px] text-subtle">{fmtDate(d.start)} – {fmtDate(d.end)}</p>
      {depts && (
        <Table className="mb-4">
          <thead><tr><Th>Department</Th><Th align="right">Income</Th><Th align="right">Expenses</Th><Th align="right">Net</Th></tr></thead>
          <tbody>{depts.map((x) => <Tr key={x.id}><Td className="font-medium">{x.name}</Td><Td align="right"><Money value={x.income} /></Td><Td align="right"><Money value={x.expenses} /></Td><Td align="right"><Money value={x.net} strong /></Td></Tr>)}</tbody>
        </Table>
      )}
      <Table>
        <tbody>
          <Groups title="Income" groups={d.income.groups} total={d.income.total} />
          <Groups title="Expenses" groups={d.expenses.groups} total={d.expenses.total} />
          <Tr><Td className="pt-4 text-[16px] font-semibold">Net profit</Td><Td align="right" className="pt-4 text-[16px]"><Money value={d.net_profit} strong /></Td></Tr>
        </tbody>
      </Table>
    </>
  );
}

function BS({ d }: { d: BalanceSheet }) {
  return (
    <>
      <Balanced ok={d.balanced} label={`Balanced as of ${fmtDate(d.end)}`} />
      <Table>
        <tbody>
          <Groups title="Assets" groups={d.assets.groups} total={d.assets.total} />
          <Groups title="Liabilities" groups={d.liabilities.groups} total={d.liabilities.total} />
          <Groups title="Equity" groups={d.equity.groups} total={d.equity.total} />
        </tbody>
      </Table>
    </>
  );
}

function TB({ d }: { d: TrialBalance }) {
  return (
    <>
      <Balanced ok={d.balanced} label={`Balanced as of ${fmtDate(d.end)}`} />
      <Table>
        <thead><tr><Th className="w-[80px]">Code</Th><Th>Account</Th><Th align="right">Debit</Th><Th align="right">Credit</Th></tr></thead>
        <tbody>
          {d.rows.map((r) => (
            <Tr key={r.id}>
              <Td className="font-mono text-[12px] text-subtle">{r.code}</Td>
              <Td><Link href={`/finance/accounts?ledger=${r.id}`} className="hover:underline">{r.name}</Link></Td>
              <Td align="right">{Number(r.debit) ? <Money value={r.debit} /> : ""}</Td>
              <Td align="right">{Number(r.credit) ? <Money value={r.credit} /> : ""}</Td>
            </Tr>
          ))}
          <Tr><Td /><Td className="font-semibold">Total</Td><Td align="right"><Money value={d.total_debit} strong /></Td><Td align="right"><Money value={d.total_credit} strong /></Td></Tr>
        </tbody>
      </Table>
    </>
  );
}

function CF({ d }: { d: CashFlow }) {
  return (
    <Table>
      <tbody>
        <Tr><Td className="font-medium">Opening cash and bank</Td><Td /><Td /><Td align="right"><Money value={d.opening} /></Td></Tr>
        {d.sections.map((s) => (
          <SectionRows key={s.name} s={s} />
        ))}
        <Tr><Td className="font-medium">Net change</Td><Td /><Td /><Td align="right"><Money value={d.net_change} /></Td></Tr>
        <Tr><Td className="font-semibold">Closing cash and bank</Td><Td /><Td /><Td align="right"><Money value={d.closing} strong /></Td></Tr>
      </tbody>
    </Table>
  );
}

function SectionRows({ s }: { s: CashFlow["sections"][number] }) {
  return (
    <>
      <Tr><Td colSpan={4} className="pt-4 text-[13px] font-semibold tracking-wide text-muted uppercase">{s.name}</Td></Tr>
      {s.rows.map((r) => (
        <Tr key={r.key}><Td className="pl-6 text-muted">{r.label}</Td><Td align="right" className="text-[13px]"><Money value={r.in} /></Td><Td align="right" className="text-[13px]"><Money value={-Number(r.out)} /></Td><Td align="right"><Money value={r.net} /></Td></Tr>
      ))}
      <Tr><Td className="font-medium">Net {s.name.toLowerCase()}</Td><Td /><Td /><Td align="right"><Money value={s.net} strong /></Td></Tr>
    </>
  );
}

function AgeingView({ d, kind }: { d: Ageing; kind: "receivables" | "payables" }) {
  return (
    <Table hide={{ sm: [2, 3, 4] }}>
      <thead><tr><Th>{kind === "receivables" ? "Customer" : "Supplier"}</Th>{d.buckets.map((b) => <Th key={b.key} align="right">{b.label}</Th>)}<Th align="right">Total</Th></tr></thead>
      <tbody>
        {d.parties.map((p) => (
          <Tr key={`${p.id}-${p.name}`}><Td className="font-medium">{p.name}</Td>{d.buckets.map((b) => <Td key={b.key} align="right" className="text-[13px]"><Money value={p[b.key] as string} /></Td>)}<Td align="right"><Money value={p.total} strong /></Td></Tr>
        ))}
        <Tr><Td className="font-semibold">Total</Td>{d.buckets.map((b) => <Td key={b.key} align="right"><Money value={d.totals[b.key]} strong /></Td>)}<Td align="right"><Money value={d.total} strong /></Td></Tr>
      </tbody>
    </Table>
  );
}

function Coll({ d }: { d: Collections }) {
  return (
    <div className="grid gap-4 p-3 md:grid-cols-2">
      <div className="md:col-span-2 flex flex-wrap gap-8 text-[14px]">
        <div><p className="text-muted">Collected</p><p className="text-[24px] font-semibold"><Money value={d.collected} decimals={0} /></p></div>
        <div><p className="text-muted">Fell due</p><p className="text-[24px] font-semibold"><Money value={d.due} decimals={0} /></p></div>
        <div><p className="text-muted">Collection efficiency</p><p className="text-[24px] font-semibold tabular">{d.efficiency === null ? "—" : `${d.efficiency}%`}</p></div>
      </div>
      <Table><thead><tr><Th>Department</Th><Th align="right">Collected</Th></tr></thead><tbody>{d.by_department.map((r) => <Tr key={r.id}><Td>{r.name}</Td><Td align="right"><Money value={r.amount} /></Td></Tr>)}</tbody></Table>
      <Table><thead><tr><Th>Source</Th><Th align="right">Collected</Th></tr></thead><tbody>{d.by_source.map((r) => <Tr key={r.label}><Td>{r.label}</Td><Td align="right"><Money value={r.amount} /></Td></Tr>)}</tbody></Table>
    </div>
  );
}

function BvA({ d }: { d: BudgetVsActual }) {
  if (!d.rows.length) return <EmptyState title="No budgets for this year" description="Set budgets on the Budgets tab." />;
  return (
    <Table hide={{ sm: [1, 2] }}>
      <thead><tr><Th>Account</Th><Th>Department</Th><Th align="right">Annual</Th><Th align="right">Budget to date</Th><Th align="right">Actual</Th><Th align="right">Variance</Th></tr></thead>
      <tbody>
        {d.rows.map((r) => (
          <Tr key={r.id}>
            <Td>{r.account.name}<div className="text-[12px] text-subtle">{r.account.code}</div></Td>
            <Td className="text-muted">{r.department}</Td>
            <Td align="right"><Money value={r.annual} /></Td>
            <Td align="right"><Money value={r.to_date} /></Td>
            <Td align="right"><Money value={r.actual} />{r.used_percent !== null && <div className="text-[12px] text-subtle tabular">{r.used_percent}%</div>}</Td>
            <Td align="right" className={r.favourable ? "text-[var(--c-green)]" : "text-danger-fg"}><Money value={r.variance} className="text-inherit" /></Td>
          </Tr>
        ))}
      </tbody>
    </Table>
  );
}

function G3b({ d }: { d: Gstr3b }) {
  const heads = ["igst", "cgst", "sgst"];
  return (
    <div className="p-3">
      <p className="mb-3 text-[14px]">Outward taxable supplies (3.1a): <Money value={d.outward_taxable} strong /></p>
      <Table>
        <thead><tr><Th /><Th align="right">IGST</Th><Th align="right">CGST</Th><Th align="right">SGST</Th></tr></thead>
        <tbody>
          <Tr><Td>Output tax</Td>{heads.map((h) => <Td key={h} align="right"><Money value={d.output_tax[h]} /></Td>)}</Tr>
          <Tr><Td>Input tax credit (4A)</Td>{heads.map((h) => <Td key={h} align="right"><Money value={d.itc[h]} /></Td>)}</Tr>
          <Tr><Td className="font-semibold">Net payable</Td>{heads.map((h) => <Td key={h} align="right"><Money value={d.net_payable[h]} strong /></Td>)}</Tr>
          <Tr><Td className="text-muted">Credit carried forward</Td>{heads.map((h) => <Td key={h} align="right"><Money value={d.carry_forward[h]} /></Td>)}</Tr>
        </tbody>
      </Table>
      <p className="mt-3 text-[13px] text-muted">TDS payable: <Money value={d.tds_payable} />. {d.note}</p>
    </div>
  );
}
