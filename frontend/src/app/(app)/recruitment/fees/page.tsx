"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ReceiptIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import { FEE_KIND, FEE_STATUS, PAY_MODE, type CandidateFee, type FeeStatus } from "@/lib/recruitment";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { SectionTabs } from "@/features/recruitment/nav";

export default function CandidateFeesPage() {
  return <RequireCapability cap="view_recruitment"><Fees /></RequireCapability>;
}

/** Register of candidate charges and receipts. Amounts follow the recruitment fee field permission. */
function Fees() {
  const [status, setStatus] = useState("");
  const q = useQuery({ queryKey: ["candidate-fees", "all", status], queryFn: () => api.get<Paginated<CandidateFee>>("/recruitment/fees", { status: status || undefined, page_size: 200 }) });
  const rows = q.data?.results ?? [];
  const paid = rows.filter((f) => f.status === "PAID" && f.amount !== undefined).reduce((a, f) => a + Number(f.amount), 0);
  return (
    <div>
      <PageHeader icon={<ReceiptIcon />} title="Candidate charges" description="Registration and service charges, within the legal caps set per division. Record payments from the candidate's page.">
        <SectionTabs section="recruitment" />
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>
          {(Object.keys(FEE_STATUS) as FeeStatus[]).map((k) => <option key={k} value={k}>{FEE_STATUS[k].label}</option>)}
        </FilterSelect>
        {rows.length > 0 && rows[0].amount !== undefined && <span className="ml-auto text-[12px] text-subtle tabular">{formatINR(paid)} collected</span>}
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load charges" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<ReceiptIcon />} title="No charges" />
      ) : (
        <Table hide={{ sm: [4] }}>
          <thead><tr><Th>Candidate</Th><Th>Charge</Th><Th align="right">Amount</Th><Th>Receipt</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((f) => (
              <Tr key={f.id}>
                <Td><Link href={`/recruitment/candidates/${f.candidate.id}?tab=fees`} className="font-medium hover:underline">{f.candidate.name}</Link> <span className="font-mono text-[12px] text-subtle">{f.candidate.code}</span></Td>
                <Td className="text-muted">{FEE_KIND[f.kind]}</Td>
                <Td align="right" className="tabular">{f.amount !== undefined ? formatINR(f.amount) : "—"}</Td>
                <Td className="text-[13px] text-muted">{f.receipt_number ? `${f.receipt_number} · ${fmtDate(f.paid_on)} · ${PAY_MODE[f.mode] ?? f.mode}` : f.due_on ? `due ${fmtDate(f.due_on)}` : "—"}</Td>
                <Td><Badge tone={FEE_STATUS[f.status].tone}>{FEE_STATUS[f.status].label}</Badge></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
