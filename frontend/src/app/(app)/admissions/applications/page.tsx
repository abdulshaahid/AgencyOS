"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { FileTextIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import { ADMISSION_STATUS, type Admission, type AdmissionStatus } from "@/lib/admissions";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { SectionTabs } from "@/features/recruitment/nav";

export default function AdmissionApplicationsPage() {
  return <RequireCapability cap="view_admissions"><Suspense fallback={<Skeleton className="h-96" />}><Applications /></Suspense></RequireCapability>;
}

function Applications() {
  const params = useSearchParams();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(params.get("status") ?? "open");
  const s = useDebounced(search);
  const q = useQuery({
    queryKey: ["admission-apps", s, status],
    queryFn: () => api.get<Paginated<Admission>>("/admissions/applications", { search: s || undefined, page_size: 200, ...(status === "open" ? { open: "1" } : status ? { status } : {}) }),
    placeholderData: (p) => p,
  });
  return (
    <div>
      <PageHeader icon={<FileTextIcon />} title="Applications" description="Every programme application in progress. Move them on from the student's page.">
        <SectionTabs section="admissions" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Student, institution, programme" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="open">In progress</option><option value="">Any status</option>
          {(Object.keys(ADMISSION_STATUS) as AdmissionStatus[]).map((k) => <option key={k} value={k}>{ADMISSION_STATUS[k].label}</option>)}
          {status.includes(",") && <option value={status}>Offers</option>}
        </FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load applications" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<FileTextIcon />} title="No applications" />
      ) : (
        <Table hide={{ sm: [2, 5] }}>
          <thead><tr><Th>Student</Th><Th>Institution</Th><Th>Programme</Th><Th>Status</Th><Th>Updated</Th></tr></thead>
          <tbody>
            {q.data.results.map((a) => (
              <Tr key={a.id}>
                <Td><Link href={`/admissions/students/${a.applicant.id}`} className="font-medium hover:underline">{a.applicant.name}</Link> <span className="font-mono text-[12px] text-subtle">{a.applicant.code}</span></Td>
                <Td>{a.institution.name}<p className="text-[12px] text-muted">{[a.institution.city, a.institution.country].filter(Boolean).join(", ")}</p></Td>
                <Td className="text-muted">{a.program.name} · {a.intake}</Td>
                <Td><Badge tone={ADMISSION_STATUS[a.status].tone}>{ADMISSION_STATUS[a.status].label}</Badge>{a.offer_expires_on && ["CONDITIONAL_OFFER", "OFFER"].includes(a.status) && <span className="ml-1 text-[12px] text-muted">by {fmtDate(a.offer_expires_on, "d MMM")}</span>}</Td>
                <Td className="text-muted tabular">{fmtDate(a.status_changed_at, "d MMM")}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
