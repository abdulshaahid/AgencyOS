"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { FileTextIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import { INVOICE_KIND, INVOICE_STATUS, type Invoice } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { InvoiceDialog } from "@/features/finance/dialogs";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function InvoicesPage() {
  return <RequireCapability cap="view_finance"><Suspense fallback={<Skeleton className="h-96" />}><Invoices /></Suspense></RequireCapability>;
}

function Invoices() {
  const params = useSearchParams();
  const [status, setStatus] = useState(params.get("status") ?? "");
  const [kind, setKind] = useState("");
  const [overdue, setOverdue] = useState(false);
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const canCreate = usePermission("finance.create");
  const s = useDebounced(search);
  const q = useQuery({
    queryKey: ["fin-invoices", status, kind, overdue, s],
    queryFn: () => api.get<Paginated<Invoice>>("/finance/invoices", { status: status || undefined, kind: kind || undefined, overdue: overdue ? 1 : undefined, search: s || undefined, page_size: 200 }),
  });
  const rows = q.data?.results ?? [];
  return (
    <div>
      <PageHeader icon={<FileTextIcon />} title="Invoices" description="GST tax invoices and credit notes. Issuing an invoice numbers it and posts it to the ledger."
        actions={canCreate ? <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> New invoice</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Number, customer or GSTIN" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>
          {Object.entries(INVOICE_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          <option value="ISSUED,PARTIAL">Unpaid</option>
        </FilterSelect>
        <FilterSelect label="Type" value={kind} onChange={setKind}>
          <option value="">Invoices and notes</option>
          {Object.entries(INVOICE_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </FilterSelect>
        <label className="flex items-center gap-1.5 text-[14px] text-muted"><input type="checkbox" checked={overdue} onChange={(e) => setOverdue(e.target.checked)} /> Overdue only</label>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load invoices" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<FileTextIcon />} title="No invoices here" description={canCreate ? "Create one, or raise it from a project payment or academy fee." : undefined} />
      ) : (
        <Table hide={{ sm: [3, 4, 6, 7] }}>
          <thead><tr><Th>Number</Th><Th>Customer</Th><Th>Date</Th><Th>Due</Th><Th align="right">Total</Th><Th align="right">Balance</Th><Th>Department</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((i) => (
              <Tr key={i.id}>
                <Td><Link href={`/finance/invoices/${i.id}`} className="font-medium hover:underline">{i.number || "Draft"}</Link>{i.kind !== "INVOICE" && <span className="ml-1.5 text-[12px] text-subtle">{INVOICE_KIND[i.kind]}</span>}</Td>
                <Td className="max-w-[220px] truncate">{i.bill_to_name}</Td>
                <Td className="text-muted">{fmtDate(i.date, "d MMM yy")}</Td>
                <Td className={i.overdue_days ? "text-danger-fg" : "text-muted"}>{i.due_date ? fmtDate(i.due_date, "d MMM") : "—"}{i.overdue_days > 0 && ` · ${i.overdue_days}d late`}</Td>
                <Td align="right"><Money value={i.total} /></Td>
                <Td align="right"><Money value={["ISSUED", "PARTIAL"].includes(i.status) ? i.balance : 0} /></Td>
                <Td className="text-muted">{i.department?.name ?? "—"}</Td>
                <Td><Badge tone={INVOICE_STATUS[i.status].tone}>{INVOICE_STATUS[i.status].label}</Badge></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <InvoiceDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}
