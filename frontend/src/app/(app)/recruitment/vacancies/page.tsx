"use client";

import { Suspense, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseIcon, PlusIcon, SealCheckIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { useDebounced, useOnChange } from "@/lib/hooks";
import { salaryRange, VACANCY_STATUS, type Vacancy, type VacancyStatus } from "@/lib/recruitment";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { AvatarStack } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { VacancyDialog } from "@/features/recruitment/dialogs";
import { SectionTabs } from "@/features/recruitment/nav";

export default function VacanciesPage() {
  return <RequireCapability cap="view_recruitment"><Suspense fallback={<Skeleton className="h-96" />}><Vacancies /></Suspense></RequireCapability>;
}

function Vacancies() {
  const me = useMe();
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("OPEN");
  const [mine, setMine] = useState("");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const s = useDebounced(search);
  useOnChange(`${s}|${status}|${mine}`, () => setPage(1));
  const q = useQuery({
    queryKey: ["vacancies", s, status, mine, page],
    queryFn: () => api.get<Paginated<Vacancy>>("/recruitment/vacancies", { search: s || undefined, status: status || undefined, mine: mine || undefined, page, page_size: 50 }),
    placeholderData: (p) => p,
  });
  const count = q.data?.count ?? 0;
  return (
    <div>
      <PageHeader icon={<BriefcaseIcon />} title="Vacancies" description="Job orders from employers. Overseas vacancies need a verified demand letter before candidates are submitted."
        actions={hasPermission(me, "recruitment.create") && <Button variant="primary" size="sm" onClick={() => setAdding(true)}><PlusIcon /> New vacancy</Button>}>
        <SectionTabs section="recruitment" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Title, code, employer" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>
          {(Object.keys(VACANCY_STATUS) as VacancyStatus[]).map((k) => <option key={k} value={k}>{VACANCY_STATUS[k].label}</option>)}
        </FilterSelect>
        <FilterSelect label="Owner" value={mine} onChange={setMine}><option value="">Everyone I can see</option><option value="1">Mine or assigned to me</option></FilterSelect>
        <span className="ml-auto text-[12px] text-subtle tabular">{count} vacanc{count === 1 ? "y" : "ies"}</span>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load vacancies" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-80" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<BriefcaseIcon />} title="No vacancies" description="Add an employer, then open a vacancy for them." />
      ) : (
        <Table hide={{ sm: [2, 3, 5], md: [5] }}>
          <thead><tr><Th>Vacancy</Th><Th>Status</Th><Th>Salary</Th><Th align="right">Openings</Th><Th align="right">In process</Th><Th>Recruiters</Th></tr></thead>
          <tbody>
            {q.data.results.map((v) => {
              const inProcess = Object.entries(v.pipeline ?? {}).filter(([k]) => !["JOINED", "REJECTED", "WITHDRAWN"].includes(k)).reduce((a, [, n]) => a + n, 0);
              return (
                <Tr key={v.id} onClick={() => router.push(`/recruitment/vacancies/${v.id}`)}>
                  <Td>
                    <p className="font-medium">{v.title} <span className="font-mono text-[12px] font-normal text-subtle">{v.code}</span></p>
                    <p className="truncate text-[12px] text-muted">{v.employer.name} · {[v.location, v.country].filter(Boolean).join(", ")}</p>
                  </Td>
                  <Td><span className="flex flex-wrap items-center gap-1"><Badge tone={VACANCY_STATUS[v.status].tone}>{VACANCY_STATUS[v.status].label}</Badge>{v.is_verified && <SealCheckIcon className="size-4 text-primary" aria-label="Demand letter verified" />}</span></Td>
                  <Td className="text-muted">{salaryRange(v.salary_min, v.salary_max, v.salary_currency, v.salary_period)}</Td>
                  <Td align="right" className="tabular">{v.joined}/{v.openings}</Td>
                  <Td align="right" className="tabular">{inProcess || "—"}</Td>
                  <Td>{v.recruiters.length > 0 ? <AvatarStack users={v.recruiters} /> : <span className="text-subtle">—</span>}</Td>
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
      {adding && <VacancyDialog open onOpenChange={setAdding} />}
    </div>
  );
}
