"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CopyIcon, FilePdfIcon, FileTextIcon, LinkSimpleIcon, PencilSimpleIcon, ReceiptIcon, XCircleIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, downloadUrl, errorMessage } from "@/lib/api";
import { fmtDate, fmtRelative } from "@/lib/format";
import { INVOICE_KIND, INVOICE_STATUS, LINK_STATUS, type Invoice, type PaymentLink, num } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/app-shell";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardHeader } from "@/components/ui/card";
import { ConfirmDialog, EmptyState, PageHeader, Prop, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { InvoiceDialog, ReceiptDialog, STATES } from "@/features/finance/dialogs";
import { Money } from "@/features/finance/ui";

export default function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireCapability cap="view_finance"><InvoiceDetail id={Number(id)} /></RequireCapability>;
}

function InvoiceDetail({ id }: { id: number }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["fin-invoice", id], queryFn: () => api.get<Invoice>(`/finance/invoices/${id}`) });
  const links = useQuery({ queryKey: ["fin-links", "invoice", id], queryFn: () => api.get<Paginated<PaymentLink>>("/finance/payment-links", { invoice: id }) });
  const canEdit = usePermission("finance.edit");
  const canCreate = usePermission("finance.create");
  const canApprove = usePermission("finance.approve");
  const [editing, setEditing] = useState(false);
  const [crediting, setCrediting] = useState(false);
  const [receiving, setReceiving] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["fin-invoice", id] }); qc.invalidateQueries({ queryKey: ["fin-invoices"] }); qc.invalidateQueries({ queryKey: ["fin-links"] }); };
  const issue = useMutation({ mutationFn: () => api.post(`/finance/invoices/${id}/issue`), onSuccess: () => { toast.success("Invoice issued and posted"); refresh(); } });
  const cancel = useMutation({ mutationFn: (reason: string) => api.post(`/finance/invoices/${id}/cancel`, { reason }), onSuccess: () => { toast.success("Cancelled; the posting was reversed"); setCancelling(false); refresh(); } });
  const link = useMutation({
    mutationFn: () => api.post<PaymentLink>("/finance/payment-links", { invoice_id: id }),
    onSuccess: (l) => { navigator.clipboard?.writeText(l.url).catch(() => undefined); toast.success("Payment link ready, copied to the clipboard"); refresh(); },
  });
  const inv = q.data;
  if (q.isError) return <EmptyState title="Couldn't load this invoice" description={errorMessage(q.error)} />;
  if (!inv) return <Skeleton className="h-96" />;
  const open = ["ISSUED", "PARTIAL"].includes(inv.status);
  const st = INVOICE_STATUS[inv.status];
  const openLink = (links.data?.results ?? []).find((l) => l.status === "CREATED");
  const interstate = num(inv.igst) > 0;
  return (
    <div>
      <Crumb label={inv.number || "Draft invoice"} />
      <PageHeader icon={<FileTextIcon />} title={<>{inv.number || "Draft invoice"} <Badge tone={st.tone} className="align-middle">{st.label}</Badge></>}
        description={`${INVOICE_KIND[inv.kind]} to ${inv.bill_to_name}${inv.against ? ` · against ${inv.against.number}` : ""}`}
        actions={<>
          {inv.status === "DRAFT" && canEdit && <Button onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>}
          {inv.status === "DRAFT" && canEdit && <Button variant="primary" loading={issue.isPending} onClick={() => issue.mutate()}>Issue</Button>}
          <a href={downloadUrl(`/finance/invoices/${id}/pdf`, inv.status === "DRAFT" ? { preview: 1 } : undefined)} target="_blank" rel="noreferrer"><Button><FilePdfIcon /> {inv.status === "DRAFT" ? "Preview" : "PDF"}</Button></a>
          {open && inv.kind === "INVOICE" && canCreate && <Button onClick={() => setReceiving(true)}><ReceiptIcon /> Record receipt</Button>}
          {open && inv.kind === "INVOICE" && <Button loading={link.isPending} onClick={() => link.mutate()}><LinkSimpleIcon /> Payment link</Button>}
          {inv.kind === "INVOICE" && inv.status !== "DRAFT" && inv.status !== "CANCELLED" && canCreate && <Button onClick={() => setCrediting(true)}>Credit note</Button>}
          {inv.status !== "DRAFT" && inv.status !== "CANCELLED" && canApprove && <Button variant="danger" onClick={() => setCancelling(true)}><XCircleIcon /> Cancel</Button>}
        </>} />

      <div className="grid gap-6 lg:grid-cols-[1fr_280px]">
        <div className="flex min-w-0 flex-col gap-6">
          <Card>
            <Table>
              <thead><tr><Th>Item</Th><Th>HSN/SAC</Th><Th align="right">Qty</Th><Th align="right">Rate</Th><Th align="right">Taxable</Th><Th align="right">GST</Th><Th align="right">Amount</Th></tr></thead>
              <tbody>
                {(inv.lines ?? []).map((l) => (
                  <Tr key={l.id}>
                    <Td>{l.description}<div className="text-[12px] text-subtle">{l.income_account.code} · {l.income_account.name}</div></Td>
                    <Td className="font-mono text-[12px] text-muted">{l.hsn_sac || "—"}</Td>
                    <Td align="right" className="tabular">{num(l.quantity)}</Td>
                    <Td align="right"><Money value={l.rate} /></Td>
                    <Td align="right"><Money value={l.taxable_value} /></Td>
                    <Td align="right" className="text-muted tabular">{num(l.tax_rate)}%</Td>
                    <Td align="right"><Money value={l.amount} /></Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
            <dl className="ml-auto grid w-full max-w-[320px] grid-cols-2 gap-y-1.5 px-4 py-4 text-[14px]">
              <dt className="text-muted">Taxable value</dt><dd className="text-right"><Money value={inv.taxable_value} /></dd>
              {interstate ? (<><dt className="text-muted">IGST</dt><dd className="text-right"><Money value={inv.igst} /></dd></>) : (
                <><dt className="text-muted">CGST</dt><dd className="text-right"><Money value={inv.cgst} /></dd><dt className="text-muted">SGST</dt><dd className="text-right"><Money value={inv.sgst} /></dd></>
              )}
              {num(inv.round_off) !== 0 && (<><dt className="text-muted">Round off</dt><dd className="text-right"><Money value={inv.round_off} /></dd></>)}
              <dt className="font-semibold">Total</dt><dd className="text-right"><Money value={inv.total} strong /></dd>
              {inv.status !== "DRAFT" && (<><dt className="text-muted">Received</dt><dd className="text-right"><Money value={inv.paid_amount} /></dd>
                <dt className="font-medium">Balance</dt><dd className="text-right"><Money value={open ? inv.balance : 0} strong /></dd></>)}
            </dl>
          </Card>
          {(inv.allocations?.length ?? 0) > 0 && (
            <Card>
              <CardHeader title="Receipts" icon={<ReceiptIcon />} hue="green" />
              <Table>
                <tbody>
                  {inv.allocations!.map((a) => (
                    <Tr key={a.receipt_id}>
                      <Td className={a.cancelled ? "line-through text-subtle" : "font-medium"}>{a.number}</Td>
                      <Td className="text-muted">{fmtDate(a.date)}</Td>
                      <Td align="right"><Money value={a.amount} /></Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            </Card>
          )}
          {(links.data?.results.length ?? 0) > 0 && (
            <Card>
              <CardHeader title="Payment links" icon={<LinkSimpleIcon />} hue="blue" description="Paid links turn into receipts automatically." />
              <Table>
                <tbody>
                  {links.data!.results.map((l) => (
                    <Tr key={l.id}>
                      <Td><Badge tone={LINK_STATUS[l.status].tone}>{LINK_STATUS[l.status].label}</Badge>{l.provider === "test" && <span className="ml-1.5 text-[12px] text-subtle">test mode</span>}</Td>
                      <Td align="right"><Money value={l.amount} /></Td>
                      <Td className="text-muted">{l.paid_at ? `Paid ${fmtRelative(l.paid_at)}` : `Created ${fmtRelative(l.created_at)}`}</Td>
                      <Td align="right">{l.status === "CREATED" && <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard?.writeText(l.url); toast.success("Link copied"); }}><CopyIcon /> Copy</Button>}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
              {l0Error(links.data!.results)}
            </Card>
          )}
        </div>
        <aside className="flex flex-col gap-3 text-[14px]">
          <Prop label="Customer">{inv.client ? <Link className="hover:underline" href={`/clients/${inv.client.id}`}>{inv.client.name}</Link> : inv.contact?.name ?? inv.bill_to_name}</Prop>
          {inv.bill_to_gstin && <Prop label="GSTIN"><span className="font-mono">{inv.bill_to_gstin}</span></Prop>}
          <Prop label="Date">{fmtDate(inv.date)}</Prop>
          {inv.due_date && <Prop label="Due">{fmtDate(inv.due_date)}{inv.overdue_days > 0 && <span className="text-danger-fg"> · {inv.overdue_days} days late</span>}</Prop>}
          <Prop label="Place of supply">{inv.place_of_supply ? `${STATES[inv.place_of_supply] ?? "State"} (${inv.place_of_supply})` : "—"}</Prop>
          <Prop label="Department">{inv.department?.name ?? "—"}{inv.business_unit && ` · ${inv.business_unit.name}`}</Prop>
          {inv.journal && <Prop label="Ledger entry"><Link className="hover:underline" href={`/finance/journals?open=${inv.journal.id}`}>{inv.journal.number}</Link></Prop>}
          {inv.reminders_sent > 0 && <Prop label="Reminders">{inv.reminders_sent} sent{inv.last_reminder_on && `, last ${fmtDate(inv.last_reminder_on, "d MMM")}`}</Prop>}
          {openLink && <Prop label="Pay online"><a className="break-all text-primary hover:underline" href={openLink.url} target="_blank" rel="noreferrer">{openLink.url}</a></Prop>}
          {inv.cancelled_reason && <Prop label="Cancelled because">{inv.cancelled_reason}</Prop>}
          {inv.notes && <Prop label="Notes">{inv.notes}</Prop>}
        </aside>
      </div>

      <InvoiceDialog open={editing} onOpenChange={setEditing} invoice={inv} />
      <InvoiceDialog open={crediting} onOpenChange={setCrediting} against={inv} />
      <ReceiptDialog open={receiving} onOpenChange={setReceiving} invoice={inv} />
      <ConfirmDialog open={cancelling} onOpenChange={setCancelling} title={`Cancel ${inv.number}?`} danger confirmLabel="Cancel invoice"
        description="The number is kept and its ledger posting is reversed. Use a credit note instead for a partial correction."
        noteLabel="Reason" noteRequired loading={cancel.isPending} onConfirm={(n) => cancel.mutate(n)} />
    </div>
  );
}

function l0Error(links: PaymentLink[]) {
  const bad = links.find((l) => l.error);
  return bad ? <p className="px-4 pb-3 text-[13px] text-warning">{bad.error}</p> : null;
}
