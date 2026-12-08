"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { IdentificationBadgeIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtShortDate } from "@/lib/format";
import { useDebounced, useOnChange } from "@/lib/hooks";
import { CANDIDATE_STATUS, ELIGIBILITY, QUALIFICATION, TRACK, type CandidateRow, type CandidateStatus } from "@/lib/recruitment";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { CandidateDialog } from "@/features/recruitment/dialogs";
import { SectionTabs } from "@/features/recruitment/nav";

export default function CandidatesPage() {
  return <RequireCapability cap="view_recruitment"><Suspense fallback={<Skeleton className="h-96" />}><Candidates /></Suspense></RequireCapability>;
}

const PAGE = 50;

function Candidates() {
  const me = useMe();
  const router = useRouter();
  const params = useSearchParams();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState(params.get("available") ? "REGISTERED,VERIFIED" : "");
  const [track, setTrack] = useState("");
  const [mine, setMine] = useState("");
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(false);
  const s = useDebounced(search);
  useOnChange(`${s}|${status}|${track}|${mine}`, () => setPage(1));
  const q = useQuery({
    queryKey: ["candidates", s, status, track, mine, page],
    queryFn: () => api.get<Paginated<CandidateRow>>("/recruitment/candidates", { search: s || undefined, status: status || undefined, track: track || undefined, mine: mine || undefined, page, page_size: PAGE }),
    placeholderData: (p) => p,
  });
  const count = q.data?.count ?? 0;
  return (
    <div>
      <PageHeader icon={<IdentificationBadgeIcon />} title="Candidates" description="Job seekers registered with the consultancy, with their documents and applications."
        actions={hasPermission(me, "recruitment.create") && <Button variant="primary" size="sm" onClick={() => setAdding(true)}><PlusIcon /> Register candidate</Button>}>
        <SectionTabs section="recruitment" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Name, code, phone, skill" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Any status</option>
          <option value="REGISTERED,VERIFIED">Available</option>
          {(Object.keys(CANDIDATE_STATUS) as CandidateStatus[]).map((k) => <option key={k} value={k}>{CANDIDATE_STATUS[k].label}</option>)}
        </FilterSelect>
        <FilterSelect label="Track" value={track} onChange={setTrack}><option value="">Domestic & overseas</option><option value="DOMESTIC">Domestic</option><option value="ABROAD">Overseas</option></FilterSelect>
        <FilterSelect label="Owner" value={mine} onChange={setMine}><option value="">Everyone I can see</option><option value="1">Mine</option></FilterSelect>
        <span className="ml-auto text-[12px] text-subtle tabular">{count} candidate{count === 1 ? "" : "s"}</span>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load candidates" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-80" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<IdentificationBadgeIcon />} title="No candidates" description="Register a candidate, or convert one from a lead." />
      ) : (
        <>
          <Table hide={{ sm: [2, 4, 5], md: [5] }}>
            <thead><tr><Th>Candidate</Th><Th>Status</Th><Th>Experience</Th><Th>Documents</Th><Th>Owner</Th><Th align="right">Registered</Th></tr></thead>
            <tbody>
              {q.data.results.map((c) => (
                <Tr key={c.id} onClick={() => router.push(`/recruitment/candidates/${c.id}`)}>
                  <Td>
                    <p className="font-medium">{c.name} <span className="font-mono text-[12px] font-normal text-subtle">{c.code}</span></p>
                    <p className="truncate text-[12px] text-muted">{c.headline || c.skills.map((x) => x.name).join(", ") || "—"}</p>
                  </Td>
                  <Td>
                    <div className="flex flex-wrap gap-1">
                      <Badge tone={CANDIDATE_STATUS[c.status].tone}>{CANDIDATE_STATUS[c.status].label}</Badge>
                      {c.track === "ABROAD" && <Badge tone={ELIGIBILITY[c.eligibility].tone}>{TRACK.ABROAD} · {ELIGIBILITY[c.eligibility].label.toLowerCase()}</Badge>}
                      {c.open_applications > 0 && <Badge tone="violet">{c.open_applications} in process</Badge>}
                    </div>
                  </Td>
                  <Td className="text-muted">{Number(c.experience_years)} yrs · {QUALIFICATION[c.highest_qualification] ?? "—"}</Td>
                  <Td>{c.docs_outstanding ? <span className="text-warning">{c.docs_outstanding} to collect</span> : <span className="text-success">Complete</span>}</Td>
                  <Td>{c.owner && <span className="flex items-center gap-1.5"><Avatar user={c.owner} size="sm" /><span className="truncate">{c.owner.full_name}</span></span>}</Td>
                  <Td align="right" className="tabular text-muted">{fmtShortDate(c.registered_on)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          {count > PAGE && (
            <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
              <span className="tabular">{(page - 1) * PAGE + 1}–{Math.min(page * PAGE, count)} of {count}</span>
              <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
              <Button size="sm" variant="ghost" disabled={page * PAGE >= count} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          )}
        </>
      )}
      {adding && <CandidateDialog open onOpenChange={setAdding} />}
    </div>
  );
}
