"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { BankIcon, ClockCountdownIcon, FileTextIcon, ReceiptIcon, ScalesIcon, TrendDownIcon, TrendUpIcon, WalletIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { formatINR } from "@/lib/format";
import { type FinanceSummary, num } from "@/lib/finance";
import { RequireCapability } from "@/components/shell/guard";
import { Card, CardHeader, StatCard } from "@/components/ui/card";
import { EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { FinanceTabs, Money, fyLabel } from "@/features/finance/ui";

export default function FinancePage() {
  return <RequireCapability cap="view_finance"><Overview /></RequireCapability>;
}

function Overview() {
  const q = useQuery({ queryKey: ["fin-summary"], queryFn: () => api.get<FinanceSummary>("/finance/summary") });
  const s = q.data;
  return (
    <div>
      <PageHeader icon={<BankIcon />} title="Finance" description={`Financial year ${fyLabel()} · every figure comes straight from the ledger.`}>
        <FinanceTabs />
      </PageHeader>
      {q.isError ? <EmptyState title="Couldn't load finance" description={errorMessage(q.error)} /> : !s ? <Skeleton className="h-72" /> : (
        <div className="flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Revenue (year to date)" value={formatINR(s.year.revenue, { decimals: 0 })} icon={<TrendUpIcon />} hue="green" />
            <StatCard label="Expenses (year to date)" value={formatINR(s.year.expenses, { decimals: 0 })} icon={<TrendDownIcon />} hue="orange" />
            <StatCard label="Net profit" value={formatINR(s.year.net_profit, { decimals: 0 })} tone={num(s.year.net_profit) < 0 ? "danger" : "good"}
              hint={`This month ${formatINR(s.month, { decimals: 0 })}`} icon={<ScalesIcon />} />
            <StatCard label="Cash and bank" value={s.company_wide ? formatINR(s.year.cash_and_bank, { decimals: 0 }) : "—"} icon={<WalletIcon />} hue="blue"
              hint={s.company_wide ? undefined : "Company-wide finance access only"} />
          </div>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Receivables" value={formatINR(s.year.receivables, { decimals: 0 })} href="/finance/reports?r=receivables"
              hint={s.overdue_invoices ? `${s.overdue_invoices} overdue · ${formatINR(s.overdue_amount, { decimals: 0 })}` : "Nothing overdue"}
              tone={s.overdue_invoices ? "warn" : "default"} icon={<FileTextIcon />} />
            <StatCard label="Payables" value={formatINR(s.year.payables, { decimals: 0 })} href="/finance/reports?r=payables"
              hint={`${s.bills_due_week} bill${s.bills_due_week === 1 ? "" : "s"} due this week`} icon={<ReceiptIcon />} />
            <StatCard label="Salaries payable" value={formatINR(s.year.salary_payable, { decimals: 0 })} icon={<ClockCountdownIcon />} />
            <StatCard label="Waiting on you" value={s.draft_invoices + s.bills_awaiting_approval}
              hint={`${s.draft_invoices} draft invoices · ${s.bills_awaiting_approval} bills to approve`} href="/finance/invoices?status=DRAFT" />
          </div>
          {s.cash.length > 0 && (
            <Card>
              <CardHeader title="Bank and cash" description="Balances as of today" icon={<WalletIcon />} hue="blue" />
              <Table>
                <thead><tr><Th>Account</Th><Th>Bank</Th><Th align="right">Balance</Th></tr></thead>
                <tbody>
                  {s.cash.map((a) => (
                    <Tr key={a.id}>
                      <Td><Link href={`/finance/accounts?ledger=${a.id}`} className="font-medium hover:underline">{a.name}</Link> <span className="font-mono text-[12px] text-subtle">{a.code}</span></Td>
                      <Td className="text-muted">{a.bank_name ? `${a.bank_name}${a.account_last4 ? ` ··${a.account_last4}` : ""}` : "—"}</Td>
                      <Td align="right"><Money value={a.balance} /></Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
