"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon, ReceiptIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { BILL_STATUS, type Bill } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/dialog";
import { EmptyState, FilterSelect, PageHeader, Prop, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { BillDialog, PaymentDialog, VendorDialog } from "@/features/finance/dialogs";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function BillsPage() {
  return <RequireCapability cap="view_finance"><Bills /></RequireCapability>;
}

function Bills() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const params = useSearchParams();
  const [openId, setOpenId] = useState<number | null>(params.get("open") ? Number(params.get("open")) : null);
  const [paying, setPaying] = useState<Bill | null>(null);
  const [addingVendor, setAddingVendor] = useState(false);
  const canCreate = usePermission("finance.create");
  const q = useQuery({ queryKey: ["fin-bills", status], queryFn: () => api.get<Paginated<Bill>>("/finance/bills", { status: status || undefined, page_size: 200 }) });
  const bill = useQuery({ queryKey: ["fin-bill", openId], queryFn: () => api.get<Bill>(`/finance/bills/${openId}`), enabled: !!openId });
  const submit = useMutation({
    mutationFn: (id: number) => api.post(`/finance/bills/${id}/submit`),
    onSuccess: () => { toast.success("Sent for approval"); qc.invalidateQueries({ queryKey: ["fin-bills"] }); qc.invalidateQueries({ queryKey: ["fin-bill"] }); },
  });
  const rows = q.data?.results ?? [];
  const b = bill.data;
  return (
    <div>
      <PageHeader icon={<ReceiptIcon />} title="Supplier bills" description="Purchases with input GST and TDS. Approved bills are posted to the ledger and become payable."
        actions={canCreate ? <><Button onClick={() => setAddingVendor(true)}><PlusIcon /> New supplier</Button><Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> New bill</Button></> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>{Object.entries(BILL_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          <option value="APPROVED,PARTIAL">To pay</option>
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load bills" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<ReceiptIcon />} title="No bills" />
      ) : (
        <Table hide={{ sm: [3, 4, 5] }}>
          <thead><tr><Th>Number</Th><Th>Supplier</Th><Th>Date</Th><Th>Due</Th><Th align="right">Payable</Th><Th align="right">Balance</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <Tr key={r.id} onClick={() => setOpenId(r.id)}>
                <Td className="font-medium">{r.number}{r.vendor_ref && <div className="text-[12px] text-subtle">{r.vendor_ref}</div>}</Td>
                <Td className="max-w-[200px] truncate">{r.vendor.name}</Td>
                <Td className="text-muted">{fmtDate(r.date, "d MMM yy")}</Td>
                <Td className="text-muted">{r.due_date ? fmtDate(r.due_date, "d MMM") : "—"}</Td>
                <Td align="right"><Money value={r.payable} /></Td>
                <Td align="right"><Money value={["APPROVED", "PARTIAL"].includes(r.status) ? r.balance : 0} /></Td>
                <Td><Badge tone={BILL_STATUS[r.status].tone}>{BILL_STATUS[r.status].label}</Badge></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <Sheet open={!!openId} onOpenChange={(o) => !o && setOpenId(null)} label="Bill">
        {!b ? <Skeleton className="m-6 h-64" /> : (
          <div className="overflow-y-auto p-6 scrollbar-thin">
            <h2 className="text-[24px] font-bold">{b.number} <Badge tone={BILL_STATUS[b.status].tone} className="align-middle">{BILL_STATUS[b.status].label}</Badge></h2>
            <p className="mt-1 text-muted">{b.vendor.name}{b.vendor.gstin && ` · ${b.vendor.gstin}`}</p>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {b.status === "DRAFT" && canCreate && <Button variant="primary" loading={submit.isPending} onClick={() => submit.mutate(b.id)}>Submit for approval</Button>}
              {["APPROVED", "PARTIAL"].includes(b.status) && canCreate && <Button variant="primary" onClick={() => setPaying(b)}>Pay</Button>}
            </div>
            <div className="mt-5 grid gap-1 text-[14px]">
              <Prop label="Bill date">{fmtDate(b.date)}</Prop><Prop label="Due">{b.due_date ? fmtDate(b.due_date) : "—"}</Prop>
              <Prop label="Department">{b.department?.name ?? "—"}</Prop><Prop label="Ledger entry">{b.journal?.number ?? "Not posted yet"}</Prop>
            </div>
            <Table className="mt-5">
              <thead><tr><Th>Line</Th><Th>Account</Th><Th align="right">Amount</Th><Th align="right">GST</Th></tr></thead>
              <tbody>{(b.lines ?? []).map((l) => <Tr key={l.id}><Td>{l.description}</Td><Td className="text-muted">{l.account.code} · {l.account.name}</Td><Td align="right"><Money value={l.amount} /></Td><Td align="right" className="text-muted">{Number(l.tax_rate)}%{!l.itc_eligible && " (no ITC)"}</Td></Tr>)}</tbody>
            </Table>
            <dl className="mt-4 ml-auto grid max-w-[300px] grid-cols-2 gap-y-1.5 text-[14px]">
              <dt className="text-muted">Taxable</dt><dd className="text-right"><Money value={b.taxable_value} /></dd>
              <dt className="text-muted">GST</dt><dd className="text-right"><Money value={Number(b.cgst) + Number(b.sgst) + Number(b.igst)} /></dd>
              <dt className="text-muted">Total</dt><dd className="text-right"><Money value={b.total} /></dd>
              {Number(b.tds_amount) > 0 && <><dt className="text-muted">TDS {b.tds_section} @ {Number(b.tds_rate)}%</dt><dd className="text-right"><Money value={-Number(b.tds_amount)} /></dd></>}
              <dt className="font-semibold">Payable</dt><dd className="text-right"><Money value={b.payable} strong /></dd>
              <dt className="text-muted">Paid</dt><dd className="text-right"><Money value={b.paid_amount} /></dd>
            </dl>
          </div>
        )}
      </Sheet>
      <BillDialog open={creating} onOpenChange={setCreating} />
      <VendorDialog open={addingVendor} onOpenChange={setAddingVendor} />
      <PaymentDialog open={!!paying} onOpenChange={(o) => !o && setPaying(null)} bill={paying ?? undefined} />
    </div>
  );
}
