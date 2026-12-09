"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { HandCoinsIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { PAYMENT_KIND, PAYMENT_STATUS, type Payment } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { PaymentDialog } from "@/features/finance/dialogs";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function PaymentsPage() {
  return <RequireCapability cap="view_finance"><Payments /></RequireCapability>;
}

function Payments() {
  const linked = Number(useSearchParams().get("open")) || null;
  const [kind, setKind] = useState("");
  const [creating, setCreating] = useState(false);
  const canCreate = usePermission("finance.create");
  const q = useQuery({ queryKey: ["fin-payments", kind], queryFn: () => api.get<Paginated<Payment>>("/finance/payments", { kind: kind || undefined, page_size: 200 }) });
  const rows = q.data?.results ?? [];
  return (
    <div>
      <PageHeader icon={<HandCoinsIcon />} title="Payments" description="Payment vouchers: supplier payments, direct expenses, refunds and transfers between accounts."
        actions={canCreate ? <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> Record a payment</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Type" value={kind} onChange={setKind}>
          <option value="">Any type</option>{Object.entries(PAYMENT_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load payments" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<HandCoinsIcon />} title="No payments" description="To pay a supplier, open the approved bill and choose Pay." />
      ) : (
        <Table hide={{ sm: [3, 5, 6] }}>
          <thead><tr><Th>Number</Th><Th>Paid to</Th><Th>Date</Th><Th align="right">Amount</Th><Th>From</Th><Th>For</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((p) => {
              const st = PAYMENT_STATUS[p.status as keyof typeof PAYMENT_STATUS];
              return (
                <Tr key={p.id} className={linked === p.id ? "[&>td]:bg-primary-soft" : undefined}>
                  <Td className="font-medium">{p.number}<div className="text-[12px] text-subtle">{PAYMENT_KIND[p.kind] ?? p.kind}</div></Td>
                  <Td className="max-w-[200px] truncate">{p.payee}</Td>
                  <Td className="text-muted">{fmtDate(p.date, "d MMM yy")}</Td>
                  <Td align="right"><Money value={p.amount} /></Td>
                  <Td className="text-muted">{p.pay_from.name}</Td>
                  <Td className="text-[13px] text-muted">{p.allocations.length ? p.allocations.map((a) => a.number).join(", ") : p.expense_account ? p.expense_account.name : "—"}</Td>
                  <Td>{st ? <Badge tone={st.tone}>{st.label}</Badge> : p.status}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
      <PaymentDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}
