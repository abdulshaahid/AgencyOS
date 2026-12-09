"use client";

import { Suspense, use, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BookOpenIcon, CalendarIcon, ChatCircleTextIcon, CurrencyInrIcon, DotsThreeIcon, ExamIcon, FunnelIcon, GlobeIcon,
  PencilSimpleIcon, PhoneIcon, PlusIcon, SignInIcon, StudentIcon, UserIcon, UsersIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import {
  ADMISSION_NEXT, ADMISSION_STATUS, ADMISSION_VERB, DESTINATION, EDU_QUALIFICATION, LEVEL, SERVICE_FEE_STATUS, SESSION_MODE,
  STUDENT_STATUS, type Admission, type AdmissionStatus, type ServiceFee, type Session, type Student,
} from "@/lib/admissions";
import { PAY_MODE } from "@/lib/recruitment";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { ConfirmDialog, EmptyState, Prop, Skeleton, Tabs } from "@/components/ui/misc";
import { errorsOf } from "@/features/it/common";
import { AdmissionMoveDialog, ApplyDialog, PayServiceFeeDialog, ServiceFeeDialog, SessionDialog, StudentDialog } from "@/features/admissions/dialogs";
import { DocumentsPanel } from "@/features/documents/checklist";
import { VisaPanel } from "@/features/documents/visa";

export default function StudentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireCapability cap="view_admissions"><Suspense fallback={<Skeleton className="h-96" />}><StudentView id={Number(id)} /></Suspense></RequireCapability>;
}

function StudentView({ id }: { id: number }) {
  const qc = useQueryClient();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = params.get("tab") ?? "applications";
  const setTab = (v: string) => router.replace(`${pathname}?tab=${v}`, { scroll: false });
  const q = useQuery({ queryKey: ["student", id], queryFn: () => api.get<Student>(`/admissions/students/${id}`) });
  const [dialog, setDialog] = useState<null | "edit" | "session" | "apply" | "hold" | "close">(null);
  const refresh = () => { ["student", "student-apps", "student-sessions", "student-fees"].forEach((k) => qc.invalidateQueries({ queryKey: [k, id] })); qc.invalidateQueries({ queryKey: ["students"] }); };
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: Record<string, unknown> }) => api.post<Student>(`/admissions/students/${id}/${path}`, body),
    onSuccess: (s) => { qc.setQueryData(["student", id], s); refresh(); setDialog(null); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });

  if (q.isError) return <EmptyState className="py-24" icon={<StudentIcon />} title="Student not found" description="They may belong to a division you can't see." action={<Link href="/admissions/students"><Button>Back to students</Button></Link>} />;
  const s = q.data;
  if (!s) return <Skeleton className="h-96" />;
  const abroad = s.destination === "ABROAD";
  const active = s.status === "COUNSELLING" || s.status === "APPLYING" || s.status === "ADMITTED";

  return (
    <div className="max-w-5xl">
      <Crumb label={`${s.code} ${s.contact.name}`} />
      <p className="font-mono text-[13px] text-muted">{s.code}</p>
      <div className="mt-1 flex flex-wrap items-end justify-between gap-3">
        <h1 className="min-w-0 text-[32px] leading-tight font-bold">{s.contact.name}</h1>
        {s.can_edit && (
          <div className="flex flex-wrap gap-1">
            {s.status === "ADMITTED" && <Button size="sm" variant="primary" loading={act.isPending && act.variables?.path === "joined"} onClick={() => act.mutate({ path: "joined" })}><SignInIcon /> Joined the course</Button>}
            {active && <Button size="sm" variant={s.status === "COUNSELLING" ? "primary" : "ghost"} onClick={() => setDialog("apply")}><PlusIcon /> Application</Button>}
            <Button size="sm" variant="ghost" onClick={() => setDialog("session")}><ChatCircleTextIcon /> Log session</Button>
            <Button size="sm" variant="ghost" onClick={() => setDialog("edit")}><PencilSimpleIcon /> Edit</Button>
            <Menu>
              <MenuTrigger asChild><Button size="icon" variant="ghost" aria-label="More"><DotsThreeIcon /></Button></MenuTrigger>
              <MenuContent>
                {s.status !== "ON_HOLD" && s.status !== "CLOSED" && <MenuItem onSelect={() => setDialog("hold")}>Put on hold…</MenuItem>}
                {(s.status === "ON_HOLD" || s.status === "CLOSED") && <MenuItem onSelect={() => act.mutate({ path: "status", body: { status: "COUNSELLING" } })}>Reopen</MenuItem>}
                {s.status !== "CLOSED" && <MenuItem danger onSelect={() => setDialog("close")}>Close the file…</MenuItem>}
              </MenuContent>
            </Menu>
          </div>
        )}
      </div>

      <div className="mt-4 grid gap-x-8 md:grid-cols-2">
        <div className="flex flex-col">
          <Prop icon={<StudentIcon />} label="Status"><Badge tone={STUDENT_STATUS[s.status].tone}>{STUDENT_STATUS[s.status].label}</Badge>{s.joined_on && <span className="ml-2 text-muted">since {fmtDate(s.joined_on)}</span>}</Prop>
          <Prop icon={<GlobeIcon />} label="Destination">{DESTINATION[s.destination]} · {s.department?.name}</Prop>
          <Prop icon={<PhoneIcon />} label="Contact"><span className="text-muted">{[s.contact.phone, s.contact.email, s.contact.city].filter(Boolean).join(" · ") || "—"}</span></Prop>
          <Prop icon={<UsersIcon />} label="Guardian"><span className="text-muted">{[s.guardian_name, s.guardian_phone].filter(Boolean).join(" · ") || "—"}</span></Prop>
          <Prop icon={<UserIcon />} label="Counsellor">{s.owner ? <span className="flex items-center gap-1.5"><Avatar user={s.owner} size="sm" />{s.owner.full_name}</span> : "—"}</Prop>
          {s.lead && <Prop icon={<FunnelIcon />} label="From lead"><Link href={`/leads/${s.lead.id}`} className="underline decoration-[var(--border-strong)] underline-offset-2">{s.lead.code} {s.lead.name}</Link></Prop>}
        </div>
        <div className="flex flex-col">
          <Prop icon={<BookOpenIcon />} label="Looking for">{LEVEL[s.level_sought]}{s.preferred_fields.length > 0 && ` in ${s.preferred_fields.join(", ")}`}</Prop>
          <Prop icon={<GlobeIcon />} label="Countries">{s.preferred_countries.join(", ") || "—"}{s.target_intake && <span className="text-muted"> · {s.target_intake}</span>}</Prop>
          <Prop icon={<ExamIcon />} label="Academics"><span className="text-muted">{[EDU_QUALIFICATION[s.highest_qualification], s.academic_score, s.graduation_year].filter(Boolean).join(" · ") || "—"}</span></Prop>
          <Prop icon={<ExamIcon />} label="Tests"><span className="text-muted">{[s.english_test && `${s.english_test} ${s.english_score}`, s.entrance_exam && `${s.entrance_exam} ${s.entrance_score}`].filter(Boolean).join(" · ") || "—"}</span></Prop>
          <Prop icon={<CurrencyInrIcon />} label="Budget">{s.budget ? formatINR(s.budget) : "—"}</Prop>
          <Prop icon={<CalendarIcon />} label="Follow-up">{s.next_follow_up_on ? fmtDate(s.next_follow_up_on) : "—"}</Prop>
        </div>
      </div>

      <Tabs className="mt-8 mb-4" value={tab} onValueChange={setTab} items={[
        { value: "applications", label: "Applications" }, { value: "sessions", label: "Counselling" }, { value: "documents", label: "Documents" },
        ...(abroad ? [{ value: "visas", label: "Student visa" }] : []), { value: "fees", label: "Service fees" },
      ]} />
      {tab === "applications" && <Applications student={s} onChange={refresh} />}
      {tab === "sessions" && <Sessions student={s} />}
      {tab === "documents" && <DocumentsPanel base={`/admissions/students/${id}`} entity="admissions.document" canEdit={s.can_edit} onChange={refresh} />}
      {tab === "visas" && <StudentVisas student={s} />}
      {tab === "fees" && <Fees student={s} />}

      {dialog === "edit" && <StudentDialog open onOpenChange={() => setDialog(null)} student={s} />}
      {dialog === "session" && <SessionDialog student={s} onClose={() => setDialog(null)} onDone={refresh} />}
      {dialog === "apply" && <ApplyDialog student={s} onClose={() => setDialog(null)} onDone={() => { refresh(); setTab("applications"); }} />}
      <ConfirmDialog open={dialog === "hold" || dialog === "close"} onOpenChange={(o) => !o && setDialog(null)} title={dialog === "hold" ? "Put on hold" : "Close the file"}
        noteLabel="Why?" noteRequired confirmLabel="Save" danger={dialog === "close"} loading={act.isPending}
        onConfirm={(note) => act.mutate({ path: "status", body: { status: dialog === "hold" ? "ON_HOLD" : "CLOSED", note } })} />
    </div>
  );
}

function Applications({ student, onChange }: { student: Student; onChange: () => void }) {
  const q = useQuery({ queryKey: ["student-apps", student.id], queryFn: () => api.get<Paginated<Admission>>("/admissions/applications", { applicant: student.id, page_size: 50 }) });
  const [move, setMove] = useState<{ app: Admission; to: AdmissionStatus } | null>(null);
  if (!q.data) return <Skeleton className="h-32" />;
  if (q.data.results.length === 0) return <EmptyState title="No applications yet" description="Add the programmes the student is applying to." />;
  return (
    <div className="flex flex-col gap-3">
      {q.data.results.map((a) => (
        <div key={a.id} className="rounded-lg px-4 py-3 shadow-[inset_0_0_0_1px_var(--border)]">
          <div className="flex flex-wrap items-center gap-2">
            <div className="min-w-0 flex-[1_1_14rem]">
              <p className="truncate"><span className="font-medium">{a.institution.name}</span> <span className="text-[13px] text-muted">· {a.program.name} · {a.intake}</span></p>
              <p className="text-[12px] text-muted">
                {[a.institution.city, a.institution.country].filter(Boolean).join(", ")}
                {a.reference && ` · ref. ${a.reference}`}
                {a.offer_conditions && ` · conditions: ${a.offer_conditions}`}
                {a.offer_expires_on && ` · accept by ${fmtDate(a.offer_expires_on)}`}
                {a.fee_amount && ` · paid ${a.fee_currency} ${Number(a.fee_amount).toLocaleString("en-IN")}`}
                {a.visa && ` · visa ${a.visa.status.toLowerCase().replace("_", " ")}`}
                {a.closed_reason && ` · ${a.closed_reason}`}
              </p>
            </div>
            <Badge tone={ADMISSION_STATUS[a.status].tone}>{ADMISSION_STATUS[a.status].label}</Badge>
            {a.can_edit && ADMISSION_NEXT[a.status].length > 0 && (
              <div className="flex flex-wrap gap-1">
                {ADMISSION_NEXT[a.status].filter((x) => !["REJECTED", "WITHDRAWN", "DEFERRED"].includes(x)).map((x) => (
                  <Button key={x} size="sm" variant={x === "CONFIRMED" ? "primary" : "ghost"} onClick={() => setMove({ app: a, to: x })}>{ADMISSION_VERB[x]}</Button>
                ))}
                <Menu>
                  <MenuTrigger asChild><Button size="icon-sm" variant="ghost" aria-label="More"><DotsThreeIcon /></Button></MenuTrigger>
                  <MenuContent>{ADMISSION_NEXT[a.status].filter((x) => ["REJECTED", "WITHDRAWN", "DEFERRED"].includes(x)).map((x) => <MenuItem key={x} onSelect={() => setMove({ app: a, to: x })}>{ADMISSION_VERB[x]}…</MenuItem>)}</MenuContent>
                </Menu>
              </div>
            )}
          </div>
        </div>
      ))}
      {move && <AdmissionMoveDialog app={move.app} to={move.to} onClose={() => setMove(null)} onDone={() => { q.refetch(); onChange(); }} />}
    </div>
  );
}

function Sessions({ student }: { student: Student }) {
  const q = useQuery({ queryKey: ["student-sessions", student.id], queryFn: () => api.get<Session[]>(`/admissions/students/${student.id}/sessions`) });
  if (!q.data) return <Skeleton className="h-32" />;
  if (q.data.length === 0) return <EmptyState title="No sessions logged" />;
  return (
    <ul className="flex flex-col gap-4">
      {q.data.map((x) => (
        <li key={x.id} className="flex gap-3">
          {x.counsellor && <Avatar user={x.counsellor} size="md" />}
          <div className="min-w-0 flex-1">
            <p className="text-[13px] text-muted">{x.counsellor?.full_name} · {fmtDate(x.held_at, "d MMM yyyy, h:mm a")} · {SESSION_MODE[x.mode]}, {x.duration_minutes} min</p>
            <p className="mt-0.5 text-[14px] whitespace-pre-wrap">{x.summary}</p>
            {x.recommendations && <p className="mt-1 text-[13px] text-muted">Recommended: {x.recommendations}</p>}
            {x.next_steps && <p className="text-[13px] text-muted">Next: {x.next_steps}</p>}
          </div>
        </li>
      ))}
    </ul>
  );
}

function StudentVisas({ student }: { student: Student }) {
  const apps = useQuery({ queryKey: ["student-apps", student.id], queryFn: () => api.get<Paginated<Admission>>("/admissions/applications", { applicant: student.id, page_size: 50 }) });
  const offers = (apps.data?.results ?? []).filter((a) => ["CONDITIONAL_OFFER", "OFFER", "ACCEPTED", "FEE_PAID", "CONFIRMED"].includes(a.status))
    .map((a) => ({ id: a.id, label: `${a.institution.name} · ${a.program.name}`, country: a.institution.country }));
  return <VisaPanel api="/admissions/visas" owner="applicant" ownerId={student.id} canEdit={student.can_edit} defaultType="STUDENT" applications={offers} />;
}

function Fees({ student }: { student: Student }) {
  const qc = useQueryClient();
  const key = ["student-fees", student.id];
  const q = useQuery({ queryKey: key, queryFn: () => api.get<ServiceFee[]>(`/admissions/students/${student.id}/fees`) });
  const [adding, setAdding] = useState(false);
  const [paying, setPaying] = useState<ServiceFee | null>(null);
  const [waiving, setWaiving] = useState<ServiceFee | null>(null);
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const waive = useMutation({
    mutationFn: ({ fee, reason }: { fee: ServiceFee; reason: string }) => api.post(`/admissions/fees/${fee.id}/waive`, { reason }),
    onSuccess: () => { refresh(); setWaiving(null); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });
  if (!q.data) return <Skeleton className="h-32" />;
  const visible = q.data.every((f) => f.amount !== undefined);
  return (
    <div>
      {student.can_edit && visible && <div className="mb-2 flex justify-end"><Button size="sm" variant="ghost" onClick={() => setAdding(true)}><PlusIcon /> Add fee</Button></div>}
      {q.data.length === 0 ? <EmptyState title="No service fees" /> : (
        <div className="flex flex-col gap-3">
          {q.data.map((f) => (
            <div key={f.id} className="rounded-lg px-4 py-3 shadow-[inset_0_0_0_1px_var(--border)]">
              <div className="flex flex-wrap items-center gap-2">
                <span className="min-w-0 flex-1 font-medium">{f.description}</span>
                {f.amount !== undefined && <span className="tabular text-[14px]">{formatINR(f.paid_amount ?? 0)} of {formatINR(f.amount)}</span>}
                <Badge tone={SERVICE_FEE_STATUS[f.status].tone}>{SERVICE_FEE_STATUS[f.status].label}</Badge>
                {f.can_edit && f.amount !== undefined && (f.status === "DUE" || f.status === "PARTIAL") && <>
                  <Button size="sm" variant="ghost" onClick={() => setPaying(f)}>Record payment</Button>
                  {f.status === "DUE" && <Button size="sm" variant="ghost" onClick={() => setWaiving(f)}>Waive</Button>}
                </>}
              </div>
              {f.payments && f.payments.length > 0 && (
                <ul className="mt-1 text-[13px] text-muted">{f.payments.map((p) => <li key={p.id}>{p.receipt_number} · {fmtDate(p.paid_on)} · {formatINR(p.amount)} by {PAY_MODE[p.mode] ?? p.mode}{p.received_by && ` · received by ${p.received_by.full_name}`}</li>)}</ul>
              )}
              {f.waived_reason && <p className="mt-1 text-[13px] text-muted">Waived: {f.waived_reason}</p>}
            </div>
          ))}
        </div>
      )}
      {adding && <ServiceFeeDialog student={student} onClose={() => setAdding(false)} onDone={refresh} />}
      {paying && <PayServiceFeeDialog fee={paying} onClose={() => setPaying(null)} onDone={refresh} />}
      <ConfirmDialog open={!!waiving} onOpenChange={(o) => !o && setWaiving(null)} title="Waive this fee" noteLabel="Why?" noteRequired confirmLabel="Waive" loading={waive.isPending}
        onConfirm={(reason) => waiving && waive.mutate({ fee: waiving, reason })} />
    </div>
  );
}
