"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { BankIcon, CaretDownIcon, CaretRightIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { INSTITUTION_KIND, LEVEL, type Institution, type Program } from "@/lib/admissions";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { InstitutionDialog, ProgramDialog } from "@/features/admissions/dialogs";
import { SectionTabs } from "@/features/recruitment/nav";

export default function InstitutionsPage() {
  return <RequireCapability cap="view_admissions"><Institutions /></RequireCapability>;
}

/** The division's catalogue of institutions and programmes (shared by everyone in the division). */
function Institutions() {
  const me = useMe();
  const [search, setSearch] = useState("");
  const [partner, setPartner] = useState("");
  const [editing, setEditing] = useState<Institution | "new" | null>(null);
  const [open, setOpen] = useState<number | null>(Number(useSearchParams().get("open")) || null);
  const s = useDebounced(search);
  const q = useQuery({
    queryKey: ["institutions", s, partner],
    queryFn: () => api.get<Paginated<Institution>>("/admissions/institutions", { search: s || undefined, partner: partner || undefined, page_size: 200 }),
    placeholderData: (p) => p,
  });
  return (
    <div>
      <PageHeader icon={<BankIcon />} title="Institutions" description="Universities and colleges your division applies to, with their programmes and intakes."
        actions={hasPermission(me, "admissions.create") && <Button variant="primary" size="sm" onClick={() => setEditing("new")}><PlusIcon /> Add institution</Button>}>
        <SectionTabs section="admissions" />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Name, city, country" />
        <FilterSelect label="Partners" value={partner} onChange={setPartner}><option value="">All institutions</option><option value="1">Partners only</option></FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load institutions" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : q.data.results.length === 0 ? (
        <EmptyState icon={<BankIcon />} title="No institutions yet" />
      ) : (
        <ul className="divide-y divide-[var(--border)] rounded-lg shadow-[inset_0_0_0_1px_var(--border)]">
          {q.data.results.map((i) => (
            <li key={i.id}>
              <div className="flex flex-wrap items-center gap-2 px-3 py-2">
                <button type="button" className="flex min-w-0 flex-1 items-center gap-2 text-left" onClick={() => setOpen(open === i.id ? null : i.id)}>
                  {open === i.id ? <CaretDownIcon className="size-3.5 text-subtle" /> : <CaretRightIcon className="size-3.5 text-subtle" />}
                  <span className="min-w-0">
                    <span className="font-medium">{i.name}</span>
                    <span className="ml-2 text-[13px] text-muted">{INSTITUTION_KIND[i.kind]} · {[i.city, i.country].filter(Boolean).join(", ")} · {i.program_count} programme{i.program_count === 1 ? "" : "s"}</span>
                  </span>
                </button>
                {i.is_partner && <Badge tone="blue">Partner{i.commission_percent !== undefined && Number(i.commission_percent) > 0 ? ` · ${Number(i.commission_percent)}%` : ""}</Badge>}
                {!i.is_active && <Badge>Not accepting</Badge>}
                {i.can_edit && <Button size="sm" variant="ghost" onClick={() => setEditing(i)}>Edit</Button>}
              </div>
              {open === i.id && <Programs institution={i} />}
            </li>
          ))}
        </ul>
      )}
      {editing && <InstitutionDialog open onOpenChange={(o) => !o && setEditing(null)} institution={editing === "new" ? undefined : editing} />}
    </div>
  );
}

function Programs({ institution }: { institution: Institution }) {
  const q = useQuery({ queryKey: ["programs", institution.id], queryFn: () => api.get<Paginated<Program>>("/admissions/programs", { institution: institution.id, page_size: 100 }) });
  const [editing, setEditing] = useState<Program | "new" | null>(null);
  return (
    <div className="px-9 pb-3">
      {!q.data ? <Skeleton className="h-16" /> : q.data.results.length === 0 ? <p className="text-[13px] text-subtle">No programmes listed.</p> : (
        <ul className="flex flex-col gap-1">
          {q.data.results.map((p) => (
            <li key={p.id} className="flex flex-wrap items-center gap-2 text-[14px]">
              <span className={p.is_active ? "" : "text-subtle line-through"}>{p.name}</span>
              <span className="text-[13px] text-muted">{LEVEL[p.level] ?? p.level}{p.intakes.length > 0 && ` · ${p.intakes.join(", ")}`}{p.tuition_fee && ` · ${p.currency} ${Number(p.tuition_fee).toLocaleString("en-IN")}/yr`}{p.english_requirement && ` · ${p.english_requirement}`}</span>
              {institution.can_edit && <Button size="sm" variant="ghost" onClick={() => setEditing(p)}>Edit</Button>}
            </li>
          ))}
        </ul>
      )}
      {institution.can_edit && <Button size="sm" variant="ghost" className="mt-1 -ml-2" onClick={() => setEditing("new")}><PlusIcon /> Programme</Button>}
      {editing && <ProgramDialog institution={institution} program={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />}
    </div>
  );
}
