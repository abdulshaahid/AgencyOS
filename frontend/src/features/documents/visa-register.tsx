"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { VISA_STATUS, VISA_TYPE, type VisaCase, type VisaStatus } from "@/lib/documents";
import type { Paginated } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { EmptyState, FilterSelect, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

/** Visa cases across the people the viewer can see (recruitment or admissions). */
export function VisaRegister({ path, personHref }: { path: string; personHref: (c: VisaCase) => string }) {
  const [status, setStatus] = useState("open");
  const q = useQuery({
    queryKey: ["visa-register", path, status],
    queryFn: () => api.get<Paginated<VisaCase>>(path, { page_size: 200, ...(status === "open" ? { open: "1" } : status ? { status } : {}) }),
  });
  return (
    <div>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="open">Open cases</option><option value="">All cases</option>
          {(Object.keys(VISA_STATUS) as VisaStatus[]).map((k) => <option key={k} value={k}>{VISA_STATUS[k].label}</option>)}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load visa cases" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : q.data.results.length === 0 ? (
        <EmptyState title="No visa cases" />
      ) : (
        <Table hide={{ sm: [2, 4], md: [4] }}>
          <thead><tr><Th>Person</Th><Th>Status</Th><Th>Visa</Th><Th>Key dates</Th><Th>Owner</Th></tr></thead>
          <tbody>
            {q.data.results.map((c) => {
              const who = c.candidate ?? c.applicant;
              return (
                <Tr key={c.id}>
                  <Td><Link href={personHref(c)} className="font-medium hover:underline">{who?.name}</Link><p className="font-mono text-[12px] text-subtle">{c.number}</p></Td>
                  <Td><Badge tone={VISA_STATUS[c.status].tone}>{VISA_STATUS[c.status].label}</Badge></Td>
                  <Td>{c.country} <span className="text-muted">· {VISA_TYPE[c.visa_type] ?? c.visa_type}</span></Td>
                  <Td className="text-[13px] text-muted">
                    {c.valid_until ? `valid to ${fmtDate(c.valid_until)}` : c.submitted_on ? `submitted ${fmtDate(c.submitted_on)}` : `opened ${fmtDate(c.created_at)}`}
                    {c.travel_date && ` · travel ${fmtDate(c.travel_date)}`}
                  </Td>
                  <Td>{c.owner && <span className="flex items-center gap-1.5"><Avatar user={c.owner} size="sm" /><span className="truncate">{c.owner.full_name}</span></span>}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
    </div>
  );
}
