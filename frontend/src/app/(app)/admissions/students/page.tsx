"use client";

import { Suspense, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { PlusIcon, StudentIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { dueLabel, fmtShortDate } from "@/lib/format";
import { useDebounced, useOnChange } from "@/lib/hooks";
import { DESTINATION, LEVEL, STUDENT_STATUS, type StudentRow, type StudentStatus } from "@/lib/admissions";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { StudentDialog } from "@/features/admissions/dialogs";
import { SectionTabs } from "@/features/recruitment/nav";

export default function StudentsPage() {
  return <RequireCapability cap="view_admissions"><Suspense fallback={<Skeleton className="h-96" />}><Students /></Suspense></RequireCapability>;
}

function Students() {
  const me = useMe();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [destination, setDestination] = useState("");
  const [mine, setMine] = useState("");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const s = useDebounced(search);
  useOnChange(`${s}|${status}|${destination}|${mine}`, () => setPage(1));
  const q = useQuery({
    queryKey: ["students", s, status, destination, mine, page],
    queryFn: () => api.get<Paginated<StudentRow>>("/admissions/students", { search: s || undefined, status: status || undefined, destination: destination || undefined, mine: mine || undefined, page, page_size: 50 }),
    placeholderData: (p) => p,
  });
  const count = q.data?.count ?? 0;
  return (
    <div>
      <PageHeader icon={<StudentIcon />} title="Students" description="Students we counsel and apply for, with their documents, applications and fees."
        actions={hasPermission(me, "admissions.create") && <Button variant="primary" size="sm" onClick={() => setAdding(true)}><PlusIcon /> Register student</Button>}>
        <SectionTabs section="admissions" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Name, code, phone" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>
          {(Object.keys(STUDENT_STATUS) as StudentStatus[]).map((k) => <option key={k} value={k}>{STUDENT_STATUS[k].label}</option>)}
        </FilterSelect>
        <FilterSelect label="Destination" value={destination} onChange={setDestination}><option value="">Abroad & India</option><option value="ABROAD">Study abroad</option><option value="INDIA">India</option></FilterSelect>
        <FilterSelect label="Owner" value={mine} onChange={setMine}><option value="">Everyone I can see</option><option value="1">Mine</option></FilterSelect>
        <span className="ml-auto text-[12px] text-subtle tabular">{count} student{count === 1 ? "" : "s"}</span>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load students" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-80" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<StudentIcon />} title="No students" description="Register a student, or convert one from a lead." />
      ) : (
        <Table hide={{ sm: [2, 3, 4], md: [4] }}>
          <thead><tr><Th>Student</Th><Th>Status</Th><Th>Looking for</Th><Th>Documents</Th><Th>Counsellor</Th><Th align="right">Follow-up</Th></tr></thead>
          <tbody>
            {q.data.results.map((r) => {
              const due = r.next_follow_up_on ? dueLabel(r.next_follow_up_on) : null;
              return (
                <Tr key={r.id} onClick={() => router.push(`/admissions/students/${r.id}`)}>
                  <Td><p className="font-medium">{r.name} <span className="font-mono text-[12px] font-normal text-subtle">{r.code}</span></p><p className="text-[12px] text-muted">{DESTINATION[r.destination]}{r.department && ` · ${r.department.code}`}</p></Td>
                  <Td><span className="flex flex-wrap gap-1"><Badge tone={STUDENT_STATUS[r.status].tone}>{STUDENT_STATUS[r.status].label}</Badge>{r.offers > 0 && <Badge tone="violet">{r.offers} offer{r.offers > 1 ? "s" : ""}</Badge>}</span></Td>
                  <Td className="text-muted">{LEVEL[r.level_sought]}{r.preferred_countries.length > 0 && ` · ${r.preferred_countries.join(", ")}`}{r.target_intake && ` · ${r.target_intake}`}</Td>
                  <Td>{r.docs_outstanding ? <span className="text-warning">{r.docs_outstanding} to collect</span> : <span className="text-success">Complete</span>}</Td>
                  <Td>{r.owner && <span className="flex items-center gap-1.5"><Avatar user={r.owner} size="sm" /><span className="truncate">{r.owner.full_name}</span></span>}</Td>
                  <Td align="right" className={due?.tone === "danger" ? "text-danger-fg" : "text-muted"}>{r.next_follow_up_on ? fmtShortDate(r.next_follow_up_on) : "—"}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
      {count > 50 && (
        <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
          <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
          <Button size="sm" variant="ghost" disabled={page * 50 >= count} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
      {adding && <StudentDialog open onOpenChange={setAdding} />}
    </div>
  );
}
