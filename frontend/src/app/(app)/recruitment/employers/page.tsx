"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BuildingsIcon, PlusIcon, SealCheckIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { EMPLOYER_STATUS, FEE_BASIS, type Employer } from "@/lib/recruitment";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { cn } from "@/lib/cn";
import { errorsOf } from "@/features/it/common";
import { EmployerDialog } from "@/features/recruitment/dialogs";
import { SectionTabs } from "@/features/recruitment/nav";

export default function EmployersPage() {
  return <RequireCapability cap="view_recruitment"><Suspense fallback={<Skeleton className="h-96" />}><Employers /></Suspense></RequireCapability>;
}

function Employers() {
  const me = useMe();
  const qc = useQueryClient();
  const focus = Number(useSearchParams().get("focus")) || null;
  const [search, setSearch] = useState("");
  const [verified, setVerified] = useState("");
  const [editing, setEditing] = useState<Employer | "new" | null>(null);
  const [verifying, setVerifying] = useState<Employer | null>(null);
  const s = useDebounced(search);
  const q = useQuery({
    queryKey: ["employers", s, verified],
    queryFn: () => api.get<Paginated<Employer>>("/recruitment/employers", { search: s || undefined, verified: verified || undefined, page_size: 200 }),
    placeholderData: (p) => p,
  });
  const verify = useMutation({
    mutationFn: ({ e, note }: { e: Employer; note: string }) => api.post(`/recruitment/employers/${e.id}/verify`, { verified: true, note }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["employers"] }); setVerifying(null); toast.success("Employer verified"); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });
  return (
    <div>
      <PageHeader icon={<BuildingsIcon />} title="Employers" description="Companies we recruit for, with their placement fee terms and replacement guarantee."
        actions={hasPermission(me, "recruitment.create") && <Button variant="primary" size="sm" onClick={() => setEditing("new")}><PlusIcon /> Add employer</Button>}>
        <SectionTabs section="recruitment" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Company, city, contact" />
        <FilterSelect label="Verified" value={verified} onChange={setVerified}><option value="">Verified or not</option><option value="1">Verified</option><option value="0">Not verified</option></FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load employers" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-80" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<BuildingsIcon />} title="No employers" />
      ) : (
        <Table hide={{ sm: [2, 3], md: [3] }}>
          <thead><tr><Th>Employer</Th><Th>Status</Th><Th>Fee terms</Th><Th align="right">Open vacancies</Th><Th align="right">Placed</Th><Th /></tr></thead>
          <tbody>
            {q.data.results.map((e) => (
              <Tr key={e.id} className={cn(focus === e.id && "bg-primary-soft")} onClick={e.can_edit ? () => setEditing(e) : undefined}>
                <Td>
                  <p className="font-medium">{e.name} <span className="font-mono text-[12px] font-normal text-subtle">{e.code}</span></p>
                  <p className="truncate text-[12px] text-muted">{[e.industry, e.city, e.country].filter(Boolean).join(" · ")}{e.contact_name && ` · ${e.contact_name}`}</p>
                </Td>
                <Td><span className="flex items-center gap-1"><Badge tone={EMPLOYER_STATUS[e.status].tone}>{EMPLOYER_STATUS[e.status].label}</Badge>{e.is_verified && <SealCheckIcon className="size-4 text-primary" aria-label="Verified" />}</span></Td>
                <Td className="text-muted">{e.fee_basis === undefined ? "Restricted" : e.fee_basis === "NONE" ? FEE_BASIS.NONE : e.fee_basis === "PERCENT" ? `${Number(e.fee_value)}% of first-year salary` : `₹${Number(e.fee_value).toLocaleString("en-IN")} per hire`}{e.replacement_days ? ` · ${e.replacement_days}-day replacement` : ""}</Td>
                <Td align="right" className="tabular">{e.open_vacancies || "—"}</Td>
                <Td align="right" className="tabular">{e.placements_count || "—"}</Td>
                <Td align="right">{e.can_edit && !e.is_verified && <Button size="sm" variant="ghost" onClick={(ev) => { ev.stopPropagation(); setVerifying(e); }}>Verify</Button>}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      {editing && <EmployerDialog open onOpenChange={(o) => !o && setEditing(null)} employer={editing === "new" ? undefined : editing} />}
      <ConfirmDialog open={!!verifying} onOpenChange={(o) => !o && setVerifying(null)} title={`Verify ${verifying?.name ?? ""}`} noteLabel="What was checked (licence, registration, demand letter)?" noteRequired confirmLabel="Verify" loading={verify.isPending}
        onConfirm={(note) => verifying && verify.mutate({ e: verifying, note })} />
    </div>
  );
}
