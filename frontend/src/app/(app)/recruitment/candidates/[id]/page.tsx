"use client";

import { Suspense, use, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BriefcaseIcon, BuildingsIcon, CertificateIcon, CheckCircleIcon, CurrencyInrIcon, DotsThreeIcon, FunnelIcon, GlobeIcon,
  IdentificationBadgeIcon, MapPinIcon, PencilSimpleIcon, PhoneIcon, PlusIcon, ShieldCheckIcon, UserIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import {
  CANDIDATE_STATUS, ELIGIBILITY, FEE_KIND, FEE_STATUS, QUALIFICATION, TRACK, type Application, type Candidate, type CandidateFee,
  type MatchResult,
} from "@/lib/recruitment";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger } from "@/components/ui/menu";
import { ConfirmDialog, EmptyState, Prop, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf } from "@/features/it/common";
import { DocumentsPanel } from "@/features/documents/checklist";
import { VisaPanel } from "@/features/documents/visa";
import { ApplicationCard } from "@/features/recruitment/applications";
import { CandidateDialog, CandidateFeeDialog, PayCandidateFeeDialog, ShortlistDialog } from "@/features/recruitment/dialogs";

export default function CandidatePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireCapability cap="view_recruitment"><Suspense fallback={<Skeleton className="h-96" />}><CandidateView id={Number(id)} /></Suspense></RequireCapability>;
}

function CandidateView({ id }: { id: number }) {
  const qc = useQueryClient();
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = params.get("tab") ?? "applications";
  const setTab = (v: string) => router.replace(`${pathname}?tab=${v}`, { scroll: false });
  const q = useQuery({ queryKey: ["candidate", id], queryFn: () => api.get<Candidate>(`/recruitment/candidates/${id}`) });
  const [editing, setEditing] = useState(false);
  const [dialog, setDialog] = useState<null | "not_eligible" | "hold" | "inactive">(null);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["candidate", id] }); qc.invalidateQueries({ queryKey: ["candidate-apps", id] }); qc.invalidateQueries({ queryKey: ["candidates"] }); };
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: Record<string, unknown> }) => api.post<Candidate>(`/recruitment/candidates/${id}/${path}`, body),
    onSuccess: (c) => { qc.setQueryData(["candidate", id], c); refresh(); setDialog(null); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });

  if (q.isError) return <EmptyState className="py-24" icon={<IdentificationBadgeIcon />} title="Candidate not found" description="They may belong to a division you can't see." action={<Link href="/recruitment/candidates"><Button>Back to candidates</Button></Link>} />;
  const c = q.data;
  if (!c) return <Skeleton className="h-96" />;
  const abroad = c.track === "ABROAD";
  const st = CANDIDATE_STATUS[c.status];
  const canFees = hasPermission(me, "recruitment.view") && c.can_edit;

  return (
    <div className="max-w-5xl">
      <Crumb label={`${c.code} ${c.contact.name}`} />
      <p className="font-mono text-[13px] text-muted">{c.code}</p>
      <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[32px] leading-tight font-bold">{c.contact.name}</h1>
          {c.headline && <p className="mt-1 text-[16px] text-muted">{c.headline}</p>}
        </div>
        {c.can_edit && (
          <div className="flex flex-wrap gap-1">
            {(c.status === "REGISTERED" || c.status === "ON_HOLD") && <Button size="sm" variant="primary" loading={act.isPending && act.variables?.path === "verify"} onClick={() => act.mutate({ path: "verify" })}><CheckCircleIcon /> Verify profile</Button>}
            {!c.resume_approved_at && <Button size="sm" variant="ghost" onClick={() => act.mutate({ path: "approve-resume" })}>Approve resume</Button>}
            {abroad && c.eligibility !== "ELIGIBLE" && <Button size="sm" variant="ghost" loading={act.isPending && act.variables?.path === "eligibility"} onClick={() => act.mutate({ path: "eligibility", body: { eligible: true } })}><ShieldCheckIcon /> Mark eligible</Button>}
            <Button size="sm" variant="ghost" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>
            <Menu>
              <MenuTrigger asChild><Button size="icon" variant="ghost" aria-label="More"><DotsThreeIcon /></Button></MenuTrigger>
              <MenuContent>
                <MenuItem onSelect={() => act.mutate({ path: "consent", body: { given: !c.share_consent } })}>{c.share_consent ? "Withdraw consent to share" : "Record consent to share profile"}</MenuItem>
                {abroad && <MenuItem onSelect={() => setDialog("not_eligible")}>Not eligible…</MenuItem>}
                <MenuSeparator />
                {c.status !== "ON_HOLD" && c.status !== "PLACED" && c.status !== "INACTIVE" && <MenuItem onSelect={() => setDialog("hold")}>Put on hold…</MenuItem>}
                {(c.status === "ON_HOLD" || c.status === "INACTIVE") && <MenuItem onSelect={() => act.mutate({ path: "status", body: { status: "REGISTERED" } })}>Reactivate</MenuItem>}
                {c.status !== "INACTIVE" && <MenuItem danger onSelect={() => setDialog("inactive")}>Mark inactive…</MenuItem>}
              </MenuContent>
            </Menu>
          </div>
        )}
      </div>

      <div className="mt-4 grid gap-x-8 md:grid-cols-2">
        <div className="flex flex-col">
          <Prop icon={<CheckCircleIcon />} label="Status">
            <span className="flex flex-wrap gap-1">
              <Badge tone={st.tone}>{st.label}</Badge>
              {abroad && <Badge tone={ELIGIBILITY[c.eligibility].tone} >{ELIGIBILITY[c.eligibility].label}</Badge>}
              <Badge tone={c.share_consent ? "green" : "slate"}>{c.share_consent ? "Consent to share" : "No consent yet"}</Badge>
            </span>
          </Prop>
          {abroad && c.eligibility_note && <Prop icon={<ShieldCheckIcon />} label="Eligibility note"><span className="text-muted">{c.eligibility_note}</span></Prop>}
          <Prop icon={<GlobeIcon />} label="Track">{TRACK[c.track]} · {c.department?.name}</Prop>
          <Prop icon={<PhoneIcon />} label="Contact"><span className="text-muted">{[c.contact.phone, c.contact.email, c.contact.city].filter(Boolean).join(" · ") || "—"}</span></Prop>
          <Prop icon={<UserIcon />} label="Recruiter">{c.owner ? <span className="flex items-center gap-1.5"><Avatar user={c.owner} size="sm" />{c.owner.full_name}</span> : "—"}</Prop>
          {c.lead && <Prop icon={<FunnelIcon />} label="From lead"><Link href={`/leads/${c.lead.id}`} className="underline decoration-[var(--border-strong)] underline-offset-2">{c.lead.code} {c.lead.name}</Link></Prop>}
        </div>
        <div className="flex flex-col">
          <Prop icon={<BriefcaseIcon />} label="Experience">{Number(c.experience_years)} years{c.current_title && ` · ${c.current_title}`}{c.current_employer && ` at ${c.current_employer}`}</Prop>
          <Prop icon={<CertificateIcon />} label="Qualification">{QUALIFICATION[c.highest_qualification] ?? "—"}</Prop>
          <Prop icon={<BuildingsIcon />} label="Skills"><span className="flex flex-wrap gap-1">{c.skills.length ? c.skills.map((s) => <Badge key={s.id}>{s.name}</Badge>) : "—"}</span></Prop>
          <Prop icon={<MapPinIcon />} label="Prefers">{c.preferred_locations.join(", ") || "—"}{c.languages.length > 0 && <span className="text-muted"> · speaks {c.languages.join(", ")}</span>}</Prop>
          <Prop icon={<CurrencyInrIcon />} label="Salary"><span className="text-muted">{c.current_salary ? `now ${formatINR(c.current_salary)}` : ""}{c.current_salary && c.expected_salary ? " · " : ""}{c.expected_salary ? `expects ${formatINR(c.expected_salary)}` : ""}{!c.current_salary && !c.expected_salary && "—"}{c.notice_period_days ? ` · ${c.notice_period_days} days' notice` : ""}</span></Prop>
        </div>
      </div>

      <Tabs className="mt-8 mb-4" value={tab} onValueChange={setTab} items={[
        { value: "applications", label: "Applications" }, { value: "matches", label: "Matching vacancies" }, { value: "documents", label: "Documents" },
        ...(abroad ? [{ value: "visas", label: "Visa" }] : []), { value: "fees", label: "Charges" }, { value: "profile", label: "History" },
      ]} />
      {tab === "applications" && <Applications candidate={c} />}
      {tab === "matches" && <Matches candidate={c} onShortlisted={() => { refresh(); setTab("applications"); }} />}
      {tab === "documents" && <DocumentsPanel base={`/recruitment/candidates/${id}`} entity="recruitment.document" canEdit={c.can_edit} onChange={refresh} />}
      {tab === "visas" && <CandidateVisas candidate={c} />}
      {tab === "fees" && <Fees candidate={c} canEdit={canFees} />}
      {tab === "profile" && <History candidate={c} />}

      {editing && <CandidateDialog open onOpenChange={setEditing} candidate={c} />}
      <ConfirmDialog open={!!dialog} onOpenChange={(o) => !o && setDialog(null)} loading={act.isPending}
        title={dialog === "not_eligible" ? "Not eligible for overseas placement" : dialog === "hold" ? "Put on hold" : "Mark inactive"}
        description={dialog === "inactive" ? "Open applications are withdrawn." : undefined}
        noteLabel="Why?" noteRequired confirmLabel="Save" danger={dialog === "inactive"}
        onConfirm={(note) => act.mutate(dialog === "not_eligible" ? { path: "eligibility", body: { eligible: false, note } } : { path: "status", body: { status: dialog === "hold" ? "ON_HOLD" : "INACTIVE", note } })} />
    </div>
  );
}

function Applications({ candidate }: { candidate: Candidate }) {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["candidate-apps", candidate.id], queryFn: () => api.get<Paginated<Application>>("/recruitment/applications", { candidate: candidate.id, page_size: 50 }) });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["candidate-apps", candidate.id] }); qc.invalidateQueries({ queryKey: ["candidate", candidate.id] }); };
  if (!q.data) return <Skeleton className="h-32" />;
  if (q.data.results.length === 0) return <EmptyState title="Not put forward yet" description="Open Matching vacancies to shortlist this candidate." />;
  return <div className="flex flex-col gap-3">{q.data.results.map((a) => <ApplicationCard key={a.id} app={a} side="candidate" onChange={refresh} />)}</div>;
}

type VacancyMatch = MatchResult & { vacancy: { id: number; code: string; title: string; employer: string; location: string; country: string; is_verified: boolean } };

function Matches({ candidate, onShortlisted }: { candidate: Candidate; onShortlisted: () => void }) {
  const q = useQuery({ queryKey: ["candidate-matches", candidate.id], queryFn: () => api.get<VacancyMatch[]>(`/recruitment/candidates/${candidate.id}/matches`) });
  const [picked, setPicked] = useState<VacancyMatch | null>(null);
  const available = candidate.status === "REGISTERED" || candidate.status === "VERIFIED";
  if (q.isError) return <EmptyState title="Couldn't load matches" description={errorsOf(q.error).detail} />;
  if (!q.data) return <Skeleton className="h-32" />;
  if (q.data.length === 0) return <EmptyState title="No open vacancies to match" description="Vacancies already applied to are left out." />;
  return (
    <>
      <Table hide={{ sm: [3] }}>
        <thead><tr><Th>Vacancy</Th><Th>Match</Th><Th>Misses</Th><Th /></tr></thead>
        <tbody>
          {q.data.map((m) => (
            <Tr key={m.vacancy.id}>
              <Td><Link href={`/recruitment/vacancies/${m.vacancy.id}`} className="font-medium hover:underline">{m.vacancy.title}</Link><p className="text-[12px] text-muted">{m.vacancy.employer} · {[m.vacancy.location, m.vacancy.country].filter(Boolean).join(", ")}</p></Td>
              <Td><span className="tabular font-medium">{m.score}%</span>{!m.eligible && <Badge tone="red" className="ml-2">Must-have missing</Badge>}</Td>
              <Td className="text-[13px] text-muted">{m.criteria.filter((x) => !x.met).map((x) => x.label).join(", ") || "—"}</Td>
              <Td align="right">{candidate.can_edit && available && <Button size="sm" variant="ghost" onClick={() => setPicked(m)}><PlusIcon /> Shortlist</Button>}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
      {picked && <ShortlistDialog candidate={{ id: candidate.id, name: candidate.contact.name }} vacancy={picked.vacancy} match={picked} onClose={() => setPicked(null)} onDone={onShortlisted} />}
    </>
  );
}

function CandidateVisas({ candidate }: { candidate: Candidate }) {
  const apps = useQuery({ queryKey: ["candidate-apps", candidate.id], queryFn: () => api.get<Paginated<Application>>("/recruitment/applications", { candidate: candidate.id, page_size: 50 }) });
  const offers = (apps.data?.results ?? []).filter((a) => a.stage === "OFFERED" || a.stage === "SELECTED" || a.stage === "JOINED")
    .map((a) => ({ id: a.id, label: `${a.vacancy.title} · ${a.vacancy.employer.name}`, country: a.vacancy.country }));
  return <VisaPanel api="/recruitment/visas" owner="candidate" ownerId={candidate.id} canEdit={candidate.can_edit} defaultType="EMPLOYMENT" applications={offers} />;
}

function Fees({ candidate, canEdit }: { candidate: Candidate; canEdit: boolean }) {
  const qc = useQueryClient();
  const key = ["candidate-fees", candidate.id];
  const q = useQuery({ queryKey: key, queryFn: () => api.get<CandidateFee[]>(`/recruitment/candidates/${candidate.id}/fees`) });
  const [adding, setAdding] = useState(false);
  const [paying, setPaying] = useState<CandidateFee | null>(null);
  const [closing, setClosing] = useState<{ fee: CandidateFee; status: "WAIVED" | "REFUNDED" } | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const close = useMutation({
    mutationFn: ({ fee, status, reason }: { fee: CandidateFee; status: string; reason: string }) => api.post(`/recruitment/fees/${fee.id}/close`, { status, reason }),
    onSuccess: () => { refresh(); setClosing(null); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });
  if (!q.data) return <Skeleton className="h-32" />;
  const hidden = q.data.some((f) => f.amount === undefined);
  return (
    <div>
      {canEdit && !hidden && <div className="mb-2 flex justify-end"><Button size="sm" variant="ghost" onClick={() => setAdding(true)}><PlusIcon /> Add charge</Button></div>}
      {q.data.length === 0 ? <EmptyState title="No charges" description="Registration or service charges appear here with their receipts." /> : (
        <Table>
          <thead><tr><Th>Charge</Th><Th align="right">Amount</Th><Th>Status</Th><Th>Receipt</Th><Th /></tr></thead>
          <tbody>
            {q.data.map((f) => (
              <Tr key={f.id}>
                <Td>{FEE_KIND[f.kind]}{f.description && <span className="text-muted"> · {f.description}</span>}</Td>
                <Td align="right" className="tabular">{f.amount !== undefined ? formatINR(f.amount) : "—"}</Td>
                <Td><Badge tone={FEE_STATUS[f.status].tone}>{FEE_STATUS[f.status].label}</Badge>{f.closed_reason && <span className="ml-1 text-[12px] text-muted">{f.closed_reason}</span>}</Td>
                <Td className="text-muted">{f.receipt_number ? `${f.receipt_number} · ${fmtDate(f.paid_on)}` : f.due_on ? `due ${fmtDate(f.due_on)}` : "—"}</Td>
                <Td align="right">
                  {canEdit && f.can_edit && f.amount !== undefined && f.status === "DUE" && <><Button size="sm" variant="ghost" onClick={() => setPaying(f)}>Record payment</Button><Button size="sm" variant="ghost" onClick={() => setClosing({ fee: f, status: "WAIVED" })}>Waive</Button></>}
                  {canEdit && f.can_edit && f.amount !== undefined && f.status === "PAID" && <Button size="sm" variant="ghost" onClick={() => setClosing({ fee: f, status: "REFUNDED" })}>Refund</Button>}
                </Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      {adding && <CandidateFeeDialog candidate={{ id: candidate.id, name: candidate.contact.name }} onClose={() => setAdding(false)} onDone={refresh} />}
      {paying && <PayCandidateFeeDialog fee={paying} onClose={() => setPaying(null)} onDone={refresh} />}
      <ConfirmDialog open={!!closing} onOpenChange={(o) => !o && setClosing(null)} title={closing?.status === "WAIVED" ? "Waive this charge" : "Refund this charge"}
        noteLabel="Why?" noteRequired confirmLabel={closing?.status === "WAIVED" ? "Waive" : "Refund"} loading={close.isPending}
        onConfirm={(reason) => closing && close.mutate({ fee: closing.fee, status: closing.status, reason })} />
    </div>
  );
}

function History({ candidate: c }: { candidate: Candidate }) {
  return (
    <div className="grid gap-8 md:grid-cols-2">
      <section>
        <h3 className="mb-2 text-[14px] font-medium">Experience</h3>
        {c.experiences.length === 0 ? <p className="text-[14px] text-subtle">None recorded.</p> : (
          <ul className="flex flex-col gap-2 text-[14px]">{c.experiences.map((e) => <li key={e.id}><p className="font-medium">{e.title} · {e.employer}</p><p className="text-[13px] text-muted">{[e.location, e.start_date && fmtDate(e.start_date, "MMM yyyy"), e.is_current ? "present" : e.end_date && fmtDate(e.end_date, "MMM yyyy")].filter(Boolean).join(" · ")}</p></li>)}</ul>
        )}
      </section>
      <section>
        <h3 className="mb-2 text-[14px] font-medium">Education</h3>
        {c.qualifications.length === 0 ? <p className="text-[14px] text-subtle">None recorded.</p> : (
          <ul className="flex flex-col gap-2 text-[14px]">{c.qualifications.map((q) => <li key={q.id}><p className="font-medium">{q.title || QUALIFICATION[q.level]}</p><p className="text-[13px] text-muted">{[q.institution, q.year, q.score].filter(Boolean).join(" · ")}</p></li>)}</ul>
        )}
      </section>
      <section className="md:col-span-2 text-[13px] text-muted">
        Registered {fmtDate(c.registered_on)}
        {c.verified_at && ` · profile verified ${fmtDate(c.verified_at)}${c.verified_by ? ` by ${c.verified_by.full_name}` : ""}`}
        {c.resume_approved_at && ` · resume approved ${fmtDate(c.resume_approved_at)}`}
        {c.eligibility_checked_at && ` · eligibility checked ${fmtDate(c.eligibility_checked_at)}`}
        {c.share_consent_at && ` · consent recorded ${fmtDate(c.share_consent_at)}`}
      </section>
    </div>
  );
}
