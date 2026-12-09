"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CopyIcon, LinkSimpleIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, fmtRelative } from "@/lib/format";
import { LINK_STATUS, type LinkStatus, type PaymentLink } from "@/lib/finance";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function PaymentLinksPage() {
  return <RequireCapability cap={["view_finance", "view_academy"]}><Links /></RequireCapability>;
}

function Links() {
  const qc = useQueryClient();
  const [status, setStatus] = useState("CREATED");
  const q = useQuery({ queryKey: ["fin-links", status], queryFn: () => api.get<Paginated<PaymentLink>>("/finance/payment-links", { status: status || undefined, page_size: 200 }) });
  const cancel = useMutation({ mutationFn: (id: number) => api.post(`/finance/payment-links/${id}/cancel`), onSuccess: () => { toast.success("Link cancelled"); qc.invalidateQueries({ queryKey: ["fin-links"] }); } });
  const rows = q.data?.results ?? [];
  const testMode = rows.some((l) => l.provider === "test");
  return (
    <div>
      <PageHeader icon={<LinkSimpleIcon />} title="Payment links" description="Online payment requests for invoices and fee instalments. When the customer pays, the receipt is recorded automatically.">
        <FinanceTabs />
      </PageHeader>
      {testMode && (
        <Callout className="mb-4" tone="yellow">Razorpay isn&apos;t connected, so links run in <b>test mode</b>: they open this app&apos;s own pay page, where a test payment can be made. Add the Razorpay keys and switch on <i>Razorpay payments</i> in Settings → Features to take real payments.</Callout>
      )}
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>{(Object.keys(LINK_STATUS) as LinkStatus[]).map((k) => <option key={k} value={k}>{LINK_STATUS[k].label}</option>)}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load links" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<LinkSimpleIcon />} title="No links here" description="Create one from an invoice, or from a student's fee instalment." />
      ) : (
        <Table hide={{ sm: [1, 3] }}>
          <thead><tr><Th>For</Th><Th>Customer</Th><Th align="right">Amount</Th><Th>When</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>
            {rows.map((l) => (
              <Tr key={l.id}>
                <Td className="font-medium">{l.invoice ? <Link href={`/finance/invoices/${l.invoice}`} className="hover:underline">{l.description}</Link> : l.description}{l.error && <div className="text-[12px] text-warning">{l.error}</div>}</Td>
                <Td className="text-muted">{l.customer_name}<div className="text-[12px] text-subtle">{l.customer_email}</div></Td>
                <Td align="right"><Money value={l.amount} /></Td>
                <Td className="text-muted">{l.paid_at ? `Paid ${fmtRelative(l.paid_at)}` : l.expires_at ? `Expires ${fmtDate(l.expires_at, "d MMM")}` : fmtRelative(l.created_at)}</Td>
                <Td><Badge tone={LINK_STATUS[l.status].tone}>{LINK_STATUS[l.status].label}</Badge></Td>
                <Td align="right">
                  {l.status === "CREATED" && <>
                    <Button variant="ghost" size="sm" onClick={() => { navigator.clipboard?.writeText(l.url); toast.success("Link copied"); }}><CopyIcon /> Copy</Button>
                    <Button variant="ghost" size="sm" loading={cancel.isPending && cancel.variables === l.id} onClick={() => cancel.mutate(l.id)}>Cancel</Button>
                  </>}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
