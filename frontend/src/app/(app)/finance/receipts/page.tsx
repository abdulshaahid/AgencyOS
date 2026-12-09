"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon, ReceiptIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import { RECEIPT_MODE, type Receipt } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { ReceiptDialog } from "@/features/finance/dialogs";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function ReceiptsPage() {
  return <RequireCapability cap="view_finance"><Receipts /></RequireCapability>;
}

function Receipts() {
  const linked = Number(useSearchParams().get("open")) || null;
  const qc = useQueryClient();
  const [mode, setMode] = useState("");
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [cancelling, setCancelling] = useState<Receipt | null>(null);
  const canCreate = usePermission("finance.create");
  const canApprove = usePermission("finance.approve");
  const s = useDebounced(search);
  const q = useQuery({ queryKey: ["fin-receipts", mode, s], queryFn: () => api.get<Paginated<Receipt>>("/finance/receipts", { mode: mode || undefined, search: s || undefined, page_size: 200 }) });
  const cancel = useMutation({
    mutationFn: ({ r, reason }: { r: Receipt; reason: string }) => api.post(`/finance/receipts/${r.id}/cancel`, { reason }),
    onSuccess: () => { toast.success("Receipt cancelled and reversed"); setCancelling(null); qc.invalidateQueries({ queryKey: ["fin-receipts"] }); qc.invalidateQueries({ queryKey: ["fin-invoices"] }); },
  });
  const rows = q.data?.results ?? [];
  return (
    <div>
      <PageHeader icon={<ReceiptIcon />} title="Receipts" description="Money received from customers. Division collections (fees, project payments) and online payments appear here as well."
        actions={canCreate ? <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> Record an advance</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Number, payer or reference" />
        <FilterSelect label="Mode" value={mode} onChange={setMode}>
          <option value="">Any mode</option>{Object.entries(RECEIPT_MODE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load receipts" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<ReceiptIcon />} title="No receipts" description="To settle an invoice, open it and record the receipt there." />
      ) : (
        <Table hide={{ sm: [3, 5, 6] }}>
          <thead><tr><Th>Number</Th><Th>Received from</Th><Th>Date</Th><Th align="right">Amount</Th><Th>Mode</Th><Th>Settles</Th><Th /></tr></thead>
          <tbody>
            {rows.map((r) => (
              <Tr key={r.id} className={linked === r.id ? "[&>td]:bg-primary-soft" : undefined}>
                <Td className={r.is_cancelled ? "text-subtle line-through" : "font-medium"}>{r.number}</Td>
                <Td className="max-w-[220px] truncate">{r.party_name}</Td>
                <Td className="text-muted">{fmtDate(r.date, "d MMM yy")}</Td>
                <Td align="right"><Money value={r.amount} />{Number(r.tds_deducted) > 0 && <div className="text-[12px] text-subtle">+ TDS <Money value={r.tds_deducted} /></div>}</Td>
                <Td className="text-muted">{RECEIPT_MODE[r.mode] ?? r.mode}{r.reference && <div className="text-[12px] text-subtle">{r.reference}</div>}</Td>
                <Td className="text-[13px]">{r.allocations.length ? r.allocations.map((a) => <Link key={a.invoice_id} href={`/finance/invoices/${a.invoice_id}`} className="mr-2 hover:underline">{a.number}</Link>) : <span className="text-subtle">Advance</span>}</Td>
                <Td align="right">{r.is_cancelled ? <Badge tone="red">Cancelled</Badge> : canApprove && <Button variant="ghost" size="sm" onClick={() => setCancelling(r)}>Cancel</Button>}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <ReceiptDialog open={creating} onOpenChange={setCreating} />
      <ConfirmDialog open={!!cancelling} onOpenChange={(o) => !o && setCancelling(null)} title={`Cancel ${cancelling?.number ?? ""}?`} danger confirmLabel="Cancel receipt"
        description="For a bounced cheque or a wrong entry. The posting is reversed and the invoices it settled reopen." noteLabel="Reason" noteRequired
        loading={cancel.isPending} onConfirm={(reason) => cancelling && cancel.mutate({ r: cancelling, reason })} />
    </div>
  );
}
