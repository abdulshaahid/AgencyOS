"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AirplaneTakeoffIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { VISA_NEXT, VISA_STATUS, VISA_TYPE, type VisaCase, type VisaStatus } from "@/lib/documents";
import { fmtDate } from "@/lib/format";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState, Skeleton } from "@/components/ui/misc";
import { errorsOf, type Errors } from "@/features/it/common";

const VERB: Partial<Record<VisaStatus, string>> = {
  SUBMITTED: "Submitted", BIOMETRICS: "Biometrics booked", UNDER_REVIEW: "Under review", APPROVED: "Approved", REFUSED: "Refused", WITHDRAWN: "Withdraw",
};

/**
 * Visa cases of one candidate or student. `api` is `/recruitment/visas` or `/admissions/visas`; `owner` the
 * owner field (`candidate` / `applicant`). Submission needs every required document verified (server-checked).
 */
export function VisaPanel({ api: path, owner, ownerId, canEdit, defaultType, applications = [], onChange }: {
  api: string; owner: "candidate" | "applicant"; ownerId: number; canEdit: boolean; defaultType: "EMPLOYMENT" | "STUDENT";
  applications?: { id: number; label: string; country: string }[]; onChange?: () => void;
}) {
  const qc = useQueryClient();
  const key = ["visas", path, ownerId];
  const q = useQuery({ queryKey: key, queryFn: () => api.get<Paginated<VisaCase>>(path, { [owner]: ownerId, page_size: 50 }) });
  const [opening, setOpening] = useState(false);
  const refresh = () => { qc.invalidateQueries({ queryKey: key }); onChange?.(); };
  if (q.isError) return <EmptyState title="Couldn't load visa cases" description={errorsOf(q.error).detail} />;
  if (!q.data) return <Skeleton className="h-32" />;
  const cases = q.data.results;
  return (
    <div>
      {canEdit && <div className="mb-2 flex justify-end"><Button size="sm" variant="ghost" onClick={() => setOpening(true)}><PlusIcon /> Open visa case</Button></div>}
      {cases.length === 0 ? <EmptyState title="No visa cases" description="Open one once an offer is accepted." /> : (
        <div className="flex flex-col gap-3">{cases.map((c) => <VisaCard key={c.id} path={path} c={c} onChange={refresh} />)}</div>
      )}
      {opening && <OpenVisaDialog path={path} owner={owner} ownerId={ownerId} defaultType={defaultType} applications={applications} onClose={() => setOpening(false)} onDone={refresh} />}
    </div>
  );
}

function VisaCard({ path, c, onChange }: { path: string; c: VisaCase; onChange: () => void }) {
  const [to, setTo] = useState<VisaStatus | null>(null);
  const [travel, setTravel] = useState(false);
  const st = VISA_STATUS[c.status];
  return (
    <div className="rounded-lg px-4 py-3 shadow-[inset_0_0_0_1px_var(--border)]">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[12px] text-muted">{c.number}</span>
        <span className="font-medium">{c.country}</span>
        <span className="text-[13px] text-muted">{VISA_TYPE[c.visa_type] ?? c.visa_type}{c.category && ` · ${c.category}`}</span>
        <Badge tone={st.tone}>{st.label}</Badge>
        {c.can_edit && (
          <div className="ml-auto flex flex-wrap gap-1">
            {VISA_NEXT[c.status].map((s) => <Button key={s} size="sm" variant={s === "APPROVED" ? "primary" : "ghost"} onClick={() => setTo(s)}>{VERB[s]}</Button>)}
            {c.status === "APPROVED" && <Button size="sm" variant="ghost" onClick={() => setTravel(true)}><AirplaneTakeoffIcon /> {c.travel_date ? "Edit travel" : "Record travel"}</Button>}
          </div>
        )}
      </div>
      <p className="mt-1 text-[13px] text-muted">
        {[c.reference_number && `Ref. ${c.reference_number}`, c.submitted_on && `submitted ${fmtDate(c.submitted_on)}`,
          c.decision_on && `decided ${fmtDate(c.decision_on)}`,
          c.valid_until && `valid ${fmtDate(c.valid_from)} – ${fmtDate(c.valid_until)}`,
          c.travel_date && `travel ${fmtDate(c.travel_date)}${c.travel_details ? ` (${c.travel_details})` : ""}`,
          c.arrived_on && `arrived ${fmtDate(c.arrived_on)}`].filter(Boolean).join(" · ") || "Being prepared"}
      </p>
      {c.refusal_reason && <p className="mt-1 text-[13px] text-danger-fg">Refused: {c.refusal_reason}</p>}
      {to && <MoveDialog path={path} c={c} to={to} onClose={() => setTo(null)} onDone={onChange} />}
      {travel && <TravelDialog path={path} c={c} onClose={() => setTravel(false)} onDone={onChange} />}
    </div>
  );
}

function MoveDialog({ path, c, to, onClose, onDone }: { path: string; c: VisaCase; to: VisaStatus; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<Record<string, string>>({});
  const [errors, setErrors] = useState<Errors>({});
  const m = useMutation({
    mutationFn: () => api.post<VisaCase>(`${path}/${c.id}/status`, { status: to, ...f }),
    onSuccess: () => { toast.success(`Visa ${VISA_STATUS[to].label.toLowerCase()}`); onDone(); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const input = (k: string, label: string, type = "text", required = false) => (
    <Field label={label} required={required} error={errors[k]}><Input type={type} value={f[k] ?? ""} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></Field>
  );
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`${c.country} visa: ${VISA_STATUS[to].label.toLowerCase()}`} size="sm"
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant={to === "REFUSED" || to === "WITHDRAWN" ? "danger" : "primary"} loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        {to === "SUBMITTED" && <>{input("reference_number", "Application reference")}{input("submitted_on", "Submitted on", "date")}</>}
        {to === "BIOMETRICS" && input("appointment_at", "Appointment", "datetime-local")}
        {to === "APPROVED" && <>{input("decision_on", "Decided on", "date")}{input("valid_from", "Valid from", "date")}{input("valid_until", "Valid until", "date", true)}</>}
        {to === "REFUSED" && <>{input("decision_on", "Decided on", "date")}<Field label="Reason given" required error={errors.refusal_reason}><Textarea rows={3} value={f.refusal_reason ?? ""} onChange={(e) => setF({ ...f, refusal_reason: e.target.value })} /></Field></>}
        {to === "WITHDRAWN" && <Field label="Why?" error={errors.note}><Textarea rows={2} value={f.note ?? ""} onChange={(e) => setF({ ...f, note: e.target.value })} /></Field>}
        {to === "UNDER_REVIEW" && <p className="text-[14px] text-muted">The embassy is reviewing the application.</p>}
        {errors.status && <p className="text-[13px] text-danger-fg">{errors.status}</p>}
        {errors.detail && !errors.status && Object.keys(errors).length === 1 && <p className="text-[13px] text-danger-fg">{errors.detail}</p>}
      </div>
    </Dialog>
  );
}

function TravelDialog({ path, c, onClose, onDone }: { path: string; c: VisaCase; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ travel_date: c.travel_date ?? "", travel_details: c.travel_details, arrived_on: c.arrived_on ?? "" });
  const [errors, setErrors] = useState<Errors>({});
  const m = useMutation({
    mutationFn: () => api.post<VisaCase>(`${path}/${c.id}/travel`, { travel_date: f.travel_date || null, travel_details: f.travel_details, arrived_on: f.arrived_on || null }),
    onSuccess: () => { toast.success("Travel recorded"); onDone(); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Travel" size="sm"
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        <Field label="Departure" error={errors.travel_date}><Input type="date" value={f.travel_date} onChange={(e) => setF({ ...f, travel_date: e.target.value })} /></Field>
        <Field label="Flight / details" error={errors.travel_details}><Input value={f.travel_details} onChange={(e) => setF({ ...f, travel_details: e.target.value })} placeholder="EK 531 COK→DXB" /></Field>
        <Field label="Arrived on" error={errors.arrived_on}><Input type="date" value={f.arrived_on} onChange={(e) => setF({ ...f, arrived_on: e.target.value })} /></Field>
        {errors.detail && Object.keys(errors).length === 1 && <p className="text-[13px] text-danger-fg">{errors.detail}</p>}
      </div>
    </Dialog>
  );
}

function OpenVisaDialog({ path, owner, ownerId, defaultType, applications, onClose, onDone }: {
  path: string; owner: string; ownerId: number; defaultType: string; applications: { id: number; label: string; country: string }[];
  onClose: () => void; onDone: () => void;
}) {
  const [f, setF] = useState({ country: applications[0]?.country ?? "", visa_type: defaultType, category: "", application_id: applications[0] ? String(applications[0].id) : "", notes: "" });
  const [errors, setErrors] = useState<Errors>({});
  const m = useMutation({
    mutationFn: () => api.post<VisaCase>(path, { [`${owner}_id`]: ownerId, ...f, application_id: f.application_id ? Number(f.application_id) : null }),
    onSuccess: (v) => { toast.success(`Visa case ${v.number} opened`); onDone(); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Open a visa case" size="sm"
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={() => m.mutate()}>Open case</Button></>}>
      <div className="flex flex-col gap-3">
        {applications.length > 0 && (
          <Field label="For" error={errors.application_id}>
            <Select value={f.application_id} onChange={(e) => { const a = applications.find((x) => String(x.id) === e.target.value); setF({ ...f, application_id: e.target.value, country: a?.country ?? f.country }); }}>
              <option value="">Not linked</option>
              {applications.map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Country" required error={errors.country}><Input value={f.country} onChange={(e) => setF({ ...f, country: e.target.value })} /></Field>
        <Field label="Visa type" error={errors.visa_type}><Select value={f.visa_type} onChange={(e) => setF({ ...f, visa_type: e.target.value })}>{Object.entries(VISA_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Category" hint="e.g. Tier 4, H-1B, Employment (Skilled)" error={errors.category}><Input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} /></Field>
        {(errors.candidate_id || errors.applicant_id || (errors.detail && Object.keys(errors).length === 1)) && <p className="text-[13px] text-danger-fg">{errors.candidate_id || errors.applicant_id || errors.detail}</p>}
      </div>
    </Dialog>
  );
}
