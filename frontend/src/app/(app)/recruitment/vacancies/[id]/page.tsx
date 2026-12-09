"use client";

import { Suspense, use, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BriefcaseIcon, BuildingsIcon, CertificateIcon, CurrencyInrIcon, DotsThreeIcon, GiftIcon, MapPinIcon, PencilSimpleIcon,
  PlusIcon, SealCheckIcon, UsersIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import {
  CANDIDATE_STATUS, ELIGIBILITY, OPEN_STAGES, QUALIFICATION, salaryRange, VACANCY_STATUS, type Application,
  type MatchResult, type Stage, type Vacancy,
} from "@/lib/recruitment";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { AvatarStack } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { ConfirmDialog, EmptyState, Prop, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf } from "@/features/it/common";
import { ApplicationCard } from "@/features/recruitment/applications";
import { ShortlistDialog, VacancyDialog } from "@/features/recruitment/dialogs";

export default function VacancyPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireCapability cap="view_recruitment"><Suspense fallback={<Skeleton className="h-96" />}><VacancyView id={Number(id)} /></Suspense></RequireCapability>;
}

function VacancyView({ id }: { id: number }) {
  const qc = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = params.get("tab") ?? "pipeline";
  const q = useQuery({ queryKey: ["vacancy", id], queryFn: () => api.get<Vacancy>(`/recruitment/vacancies/${id}`) });
  const [editing, setEditing] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["vacancy", id] }); qc.invalidateQueries({ queryKey: ["vacancy-apps", id] }); qc.invalidateQueries({ queryKey: ["vacancy-matches", id] }); qc.invalidateQueries({ queryKey: ["vacancies"] }); };
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: Record<string, unknown> }) => api.post<Vacancy>(`/recruitment/vacancies/${id}/${path}`, body),
    onSuccess: (v) => { qc.setQueryData(["vacancy", id], v); refresh(); setVerifying(false); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });
  if (q.isError) return <EmptyState className="py-24" icon={<BriefcaseIcon />} title="Vacancy not found" action={<Link href="/recruitment/vacancies"><Button>Back to vacancies</Button></Link>} />;
  const v = q.data;
  if (!v) return <Skeleton className="h-96" />;
  const abroad = v.country && v.country.toLowerCase() !== "india";
  return (
    <div className="max-w-5xl">
      <Crumb label={`${v.code} ${v.title}`} />
      <p className="font-mono text-[13px] text-muted">{v.code}</p>
      <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[32px] leading-tight font-bold">{v.title}</h1>
          <p className="mt-1 text-[16px] text-muted"><Link href={`/recruitment/employers?focus=${v.employer.id}`} className="hover:underline">{v.employer.name}</Link> · {[v.location, v.country].filter(Boolean).join(", ")}</p>
        </div>
        {v.can_edit && (
          <div className="flex flex-wrap gap-1">
            {(v.status === "DRAFT" || v.status === "ON_HOLD" || v.status === "CLOSED") && <Button size="sm" variant="primary" onClick={() => act.mutate({ path: "status", body: { status: "OPEN" } })}>Open</Button>}
            {!v.is_verified && <Button size="sm" variant={abroad ? "primary" : "ghost"} onClick={() => setVerifying(true)}><SealCheckIcon /> Verify demand letter</Button>}
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>
            {v.status === "OPEN" && (
              <Menu>
                <MenuTrigger asChild><Button size="icon" variant="ghost" aria-label="More"><DotsThreeIcon /></Button></MenuTrigger>
                <MenuContent>
                  <MenuItem onSelect={() => act.mutate({ path: "status", body: { status: "ON_HOLD" } })}>Put on hold</MenuItem>
                  <MenuItem onSelect={() => act.mutate({ path: "status", body: { status: "FILLED" } })}>Mark filled</MenuItem>
                  <MenuItem onSelect={() => act.mutate({ path: "status", body: { status: "CLOSED" } })}>Close</MenuItem>
                </MenuContent>
              </Menu>
            )}
          </div>
        )}
      </div>
      <div className="mt-4 grid gap-x-8 md:grid-cols-2">
        <div className="flex flex-col">
          <Prop icon={<BriefcaseIcon />} label="Status"><span className="flex flex-wrap gap-1"><Badge tone={VACANCY_STATUS[v.status].tone}>{VACANCY_STATUS[v.status].label}</Badge>{v.is_verified ? <Badge tone="green">Demand letter verified</Badge> : abroad && <Badge tone="amber">Demand letter not verified</Badge>}</span></Prop>
          <Prop icon={<UsersIcon />} label="Openings">{v.joined} of {v.openings} filled{v.closes_on && <span className="text-muted"> · closes {fmtDate(v.closes_on)}</span>}</Prop>
          <Prop icon={<CurrencyInrIcon />} label="Salary">{salaryRange(v.salary_min, v.salary_max, v.salary_currency, v.salary_period)}</Prop>
          {v.benefits && <Prop icon={<GiftIcon />} label="Benefits"><span className="text-muted">{v.benefits}</span></Prop>}
        </div>
        <div className="flex flex-col">
          <Prop icon={<CertificateIcon />} label="Needs">{Number(v.experience_min)}{v.experience_max ? `–${Number(v.experience_max)}` : "+"} years · {v.qualification_min ? QUALIFICATION[v.qualification_min] : "any qualification"}</Prop>
          <Prop icon={<BuildingsIcon />} label="Skills"><span className="flex flex-wrap gap-1">{v.requirements.length ? v.requirements.map((r) => <Badge key={r.id} tone={r.is_mandatory ? "blue" : "neutral"}>{r.label}{r.is_mandatory ? " · must" : ""}</Badge>) : "—"}</span></Prop>
          <Prop icon={<MapPinIcon />} label="Category">{v.category?.name ?? "—"}</Prop>
          <Prop icon={<UsersIcon />} label="Recruiters">{v.recruiters.length ? <span className="flex items-center gap-2"><AvatarStack users={v.recruiters} /><span className="text-muted">{v.recruiters.map((r) => r.full_name).join(", ")}</span></span> : "—"}</Prop>
        </div>
      </div>
      {v.description && <p className="mt-4 max-w-3xl text-[15px] whitespace-pre-wrap">{v.description}</p>}

      <Tabs className="mt-8 mb-4" value={tab} onValueChange={(t) => router.replace(`${pathname}?tab=${t}`, { scroll: false })} items={[
        { value: "pipeline", label: "Pipeline", count: Object.entries(v.pipeline ?? {}).filter(([k]) => OPEN_STAGES.includes(k as Stage)).reduce((a, [, n]) => a + n, 0) },
        { value: "matches", label: "Matching candidates" },
      ]} />
      {tab === "pipeline" && <Pipeline vacancy={v} onChange={refresh} />}
      {tab === "matches" && <Matches vacancy={v} onShortlisted={refresh} />}
      {editing && <VacancyDialog open onOpenChange={setEditing} vacancy={v} />}
      <ConfirmDialog open={verifying} onOpenChange={setVerifying} title="Verify the vacancy" noteLabel="What was checked (demand letter, job order, attestation)?" noteRequired confirmLabel="Verify" loading={act.isPending}
        onConfirm={(note) => act.mutate({ path: "verify", body: { note } })} />
    </div>
  );
}

function Pipeline({ vacancy, onChange }: { vacancy: Vacancy; onChange: () => void }) {
  const q = useQuery({ queryKey: ["vacancy-apps", vacancy.id], queryFn: () => api.get<Paginated<Application>>("/recruitment/applications", { vacancy: vacancy.id, page_size: 100 }) });
  const [closed, setClosed] = useState(false);
  if (!q.data) return <Skeleton className="h-32" />;
  const open = q.data.results.filter((a) => OPEN_STAGES.includes(a.stage) || a.stage === "JOINED");
  const done = q.data.results.filter((a) => a.stage === "REJECTED" || a.stage === "WITHDRAWN");
  if (q.data.results.length === 0) return <EmptyState title="No candidates yet" description="Shortlist from Matching candidates." />;
  return (
    <div className="flex flex-col gap-3">
      {open.map((a) => <ApplicationCard key={a.id} app={a} side="vacancy" currency={vacancy.salary_currency} onChange={onChange} />)}
      {done.length > 0 && (
        <button type="button" className="self-start text-[13px] text-muted hover:text-foreground" onClick={() => setClosed(!closed)}>{closed ? "Hide" : "Show"} {done.length} not taken forward</button>
      )}
      {closed && done.map((a) => <ApplicationCard key={a.id} app={a} side="vacancy" onChange={onChange} />)}
    </div>
  );
}

type CandidateMatch = MatchResult & { candidate: { id: number; code: string; name: string; headline: string; experience_years: string; status: keyof typeof CANDIDATE_STATUS; eligibility: keyof typeof ELIGIBILITY; track: string } };

function Matches({ vacancy, onShortlisted }: { vacancy: Vacancy; onShortlisted: () => void }) {
  const q = useQuery({ queryKey: ["vacancy-matches", vacancy.id], queryFn: () => api.get<CandidateMatch[]>(`/recruitment/vacancies/${vacancy.id}/matches`) });
  const [picked, setPicked] = useState<CandidateMatch | null>(null);
  if (q.isError) return <EmptyState title="Couldn't load matches" description={errorsOf(q.error).detail} />;
  if (!q.data) return <Skeleton className="h-32" />;
  if (q.data.length === 0) return <EmptyState title="No available candidates" description="Candidates already in the pipeline are left out." />;
  return (
    <>
      <Table hide={{ sm: [3] }}>
        <thead><tr><Th>Candidate</Th><Th>Match</Th><Th>Misses</Th><Th /></tr></thead>
        <tbody>
          {q.data.map((m) => (
            <Tr key={m.candidate.id}>
              <Td>
                <Link href={`/recruitment/candidates/${m.candidate.id}`} className="font-medium hover:underline">{m.candidate.name}</Link>
                <p className="text-[12px] text-muted">{m.candidate.headline || `${Number(m.candidate.experience_years)} yrs`} · {CANDIDATE_STATUS[m.candidate.status].label}{m.candidate.track === "ABROAD" && ` · ${ELIGIBILITY[m.candidate.eligibility].label.toLowerCase()}`}</p>
              </Td>
              <Td><span className="tabular font-medium">{m.score}%</span>{!m.eligible && <Badge tone="red" className="ml-2">Must-have missing</Badge>}</Td>
              <Td className="text-[13px] text-muted">{m.criteria.filter((x) => !x.met).map((x) => x.label).join(", ") || "—"}</Td>
              <Td align="right">{vacancy.status === "OPEN" && <Button size="sm" variant="ghost" onClick={() => setPicked(m)}><PlusIcon /> Shortlist</Button>}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
      {picked && <ShortlistDialog candidate={picked.candidate} vacancy={vacancy} match={picked} onClose={() => setPicked(null)} onDone={onShortlisted} />}
    </>
  );
}

