"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { ReceiptIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import { SERVICE_FEE_STATUS, type ServiceFee } from "@/lib/admissions";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { SectionTabs } from "@/features/recruitment/nav";

export default function ServiceFeesPage() {
  return <RequireCapability cap="view_admissions"><Fees /></RequireCapability>;
}

function Fees() {
  const [status, setStatus] = useState("DUE,PARTIAL");
  const q = useQuery({ queryKey: ["service-fees", status], queryFn: () => api.get<Paginated<ServiceFee>>("/admissions/fees", { status: status || undefined, page_size: 200 }) });
  const rows = q.data?.results ?? [];
  const outstanding = rows.reduce((a, f) => a + (f.balance !== undefined && f.status !== "WAIVED" ? Number(f.balance) : 0), 0);
  return (
    <div>
      <PageHeader icon={<ReceiptIcon />} title="Service fees" description="Counselling and service packages, part payments and receipts. Record payments from the student's page.">
        <SectionTabs section="admissions" />
      </PageHeader>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="DUE,PARTIAL">Outstanding</option><option value="">All fees</option><option value="PAID">Paid</option><option value="WAIVED">Waived</option>
        </FilterSelect>
        {rows.length > 0 && rows[0].balance !== undefined && <span className="ml-auto text-[12px] text-subtle tabular">{formatINR(outstanding)} outstanding</span>}
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load fees" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<ReceiptIcon />} title="Nothing here" />
      ) : (
        <Table hide={{ sm: [1, 4] }}>
          <thead><tr><Th>Student</Th><Th>For</Th><Th align="right">Paid</Th><Th>Status</Th><Th>Last receipt</Th></tr></thead>
          <tbody>
            {rows.map((f) => {
              const last = f.payments?.[f.payments.length - 1];
              return (
                <Tr key={f.id}>
                  <Td><Link href={`/admissions/students/${f.applicant.id}?tab=fees`} className="font-medium hover:underline">{f.applicant.name}</Link> <span className="font-mono text-[12px] text-subtle">{f.applicant.code}</span></Td>
                  <Td className="text-muted">{f.description}{f.due_on && ` · due ${fmtDate(f.due_on, "d MMM")}`}</Td>
                  <Td align="right" className="tabular">{f.amount !== undefined ? `${formatINR(f.paid_amount ?? 0)} / ${formatINR(f.amount)}` : "—"}</Td>
                  <Td><Badge tone={SERVICE_FEE_STATUS[f.status].tone}>{SERVICE_FEE_STATUS[f.status].label}</Badge></Td>
                  <Td className="text-[13px] text-muted">{last ? `${last.receipt_number} · ${fmtDate(last.paid_on, "d MMM")}` : "—"}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </div>
  );
}
