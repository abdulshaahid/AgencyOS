"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { CalendarPlusIcon, CheckIcon, DotsThreeIcon, HandshakeIcon, PaperPlaneTiltIcon, SignInIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { INTERVIEW_MODE, INTERVIEW_RESULT, STAGE, type Application, type InterviewMini } from "@/lib/recruitment";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { ConfirmDialog } from "@/components/ui/misc";
import { errorsOf, type Errors } from "@/features/it/common";
import { InterviewDialog, OfferDialog } from "./dialogs";

/**
 * One candidate's application to one vacancy, with the next steps for its stage. `side` decides what the card
 * names: the vacancy (on a candidate's page) or the candidate (on a vacancy's page).
 */
export function ApplicationCard({ app, side, currency = "INR", onChange }: { app: Application; side: "candidate" | "vacancy"; currency?: string; onChange: () => void }) {
  const [dialog, setDialog] = useState<null | "interview" | "offer" | "join" | "reject" | "withdraw" | "decline">(null);
  const act = useMutation({
    mutationFn: ({ path, body }: { path: string; body?: Record<string, unknown> }) => api.post<Application>(`/recruitment/applications/${app.id}/${path}`, body),
    onSuccess: () => { onChange(); setDialog(null); },
    onError: (e) => toast.error(errorsOf(e).detail),
  });
  const st = STAGE[app.stage];
  const s = app.stage;
  const offer = app.offer;
  const closed = s === "JOINED" || s === "REJECTED" || s === "WITHDRAWN";
  const title = side === "candidate"
    ? <Link href={`/recruitment/vacancies/${app.vacancy.id}`} className="font-medium hover:underline">{app.vacancy.title}</Link>
    : <Link href={`/recruitment/candidates/${app.candidate.id}`} className="font-medium hover:underline">{app.candidate.name}</Link>;
  const sub = side === "candidate" ? `${app.vacancy.employer.name} · ${[app.vacancy.location, app.vacancy.country].filter(Boolean).join(", ")}` : app.candidate.code;

  return (
    <div className="rounded-lg px-4 py-3 shadow-[inset_0_0_0_1px_var(--border)]">
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-[1_1_14rem]">
          <p className="truncate">{title} <span className="text-[13px] text-muted">· {sub}</span></p>
          <p className="text-[12px] text-muted">
            {app.match_score}% match{app.override_reason && <> · put forward: {app.override_reason}</>}
            {app.closed_reason && <> · {app.closed_reason}</>}
          </p>
        </div>
        <Badge tone={st.tone}>{st.label}</Badge>
        {app.can_edit && !closed && (
          <div className="flex flex-wrap gap-1">
            {s === "SHORTLISTED" && <Button size="sm" variant="primary" loading={act.isPending} onClick={() => act.mutate({ path: "stage", body: { stage: "SUBMITTED" } })}><PaperPlaneTiltIcon /> Submit to employer</Button>}
            {(s === "SUBMITTED" || s === "INTERVIEW") && <Button size="sm" variant="ghost" onClick={() => setDialog("interview")}><CalendarPlusIcon /> Interview</Button>}
            {(s === "SUBMITTED" || s === "INTERVIEW") && <Button size="sm" variant="primary" loading={act.isPending} onClick={() => act.mutate({ path: "stage", body: { stage: "SELECTED" } })}><CheckIcon /> Selected</Button>}
            {s === "SELECTED" && <Button size="sm" variant="primary" onClick={() => setDialog("offer")}><HandshakeIcon /> Record offer</Button>}
            {s === "OFFERED" && offer?.status === "EXTENDED" && <>
              <Button size="sm" variant="primary" loading={act.isPending} onClick={() => act.mutate({ path: "offer/respond", body: { accepted: true } })}>Accepted</Button>
              <Button size="sm" variant="ghost" onClick={() => setDialog("decline")}>Declined</Button>
            </>}
            {s === "OFFERED" && offer?.status === "ACCEPTED" && <Button size="sm" variant="primary" onClick={() => setDialog("join")}><SignInIcon /> Record joining</Button>}
            <Menu>
              <MenuTrigger asChild><Button size="icon-sm" variant="ghost" aria-label="More"><DotsThreeIcon /></Button></MenuTrigger>
              <MenuContent>
                <MenuItem onSelect={() => setDialog("reject")}>Rejected…</MenuItem>
                <MenuItem onSelect={() => setDialog("withdraw")}>Withdraw…</MenuItem>
              </MenuContent>
            </Menu>
          </div>
        )}
        {s === "JOINED" && app.placement_id && <Link href={`/recruitment/placements?focus=${app.placement_id}`}><Button size="sm" variant="ghost">Placement</Button></Link>}
      </div>
      {offer && (
        <p className="mt-1.5 text-[13px] text-muted">
          Offer: {offer.salary_currency} {Number(offer.salary).toLocaleString("en-IN")} / {offer.salary_period === "MONTH" ? "month" : "year"}
          {offer.joining_date && ` · joining ${fmtDate(offer.joining_date)}`}
          {offer.respond_by && offer.status === "EXTENDED" && ` · reply by ${fmtDate(offer.respond_by)}`}
          {` · ${offer.status.toLowerCase()}`}{offer.decline_reason && `: ${offer.decline_reason}`}
        </p>
      )}
      {app.interviews && app.interviews.length > 0 && (
        <ul className="mt-2 flex flex-col gap-1">{app.interviews.map((iv) => <InterviewLine key={iv.id} iv={iv} canEdit={app.can_edit} onChange={onChange} />)}</ul>
      )}
      {dialog === "interview" && <InterviewDialog app={app} onClose={() => setDialog(null)} onDone={onChange} />}
      {dialog === "offer" && <OfferDialog app={app} salaryCurrency={currency} onClose={() => setDialog(null)} onDone={onChange} />}
      {dialog === "join" && <JoinDialog app={app} onClose={() => setDialog(null)} onDone={onChange} />}
      <ConfirmDialog open={dialog === "reject" || dialog === "withdraw" || dialog === "decline"} onOpenChange={(o) => !o && setDialog(null)}
        title={dialog === "decline" ? "Offer declined" : dialog === "reject" ? "Not taken forward" : "Withdraw the candidate"} noteLabel={dialog === "decline" ? "Why did they decline?" : "Why?"} noteRequired danger
        confirmLabel="Save" loading={act.isPending}
        onConfirm={(note) => act.mutate(dialog === "decline"
          ? { path: "offer/respond", body: { accepted: false, reason: note } }
          : { path: "stage", body: { stage: dialog === "reject" ? "REJECTED" : "WITHDRAWN", note } })} />
    </div>
  );
}

function InterviewLine({ iv, canEdit, onChange }: { iv: InterviewMini; canEdit: boolean; onChange: () => void }) {
  const [closing, setClosing] = useState(false);
  const [now] = useState(() => Date.now());
  const past = new Date(iv.scheduled_at).getTime() < now;
  return (
    <li className="flex flex-wrap items-center gap-2 text-[13px]">
      <span className="text-muted">{iv.title || `Round ${iv.round}`}</span>
      <span className="tabular">{fmtDate(iv.scheduled_at, "d MMM, h:mm a")}</span>
      <span className="text-subtle">{INTERVIEW_MODE[iv.mode]}{iv.interviewer && ` · ${iv.interviewer}`}</span>
      {iv.status === "SCHEDULED" ? <Badge tone={past ? "amber" : "blue"}>{past ? "Result pending" : "Scheduled"}</Badge>
        : iv.status === "COMPLETED" ? <Badge tone={iv.result === "PASSED" ? "green" : iv.result === "FAILED" ? "red" : "slate"}>{INTERVIEW_RESULT[iv.result]}</Badge>
          : <Badge tone="neutral">{iv.status === "NO_SHOW" ? "No-show" : "Cancelled"}</Badge>}
      {canEdit && iv.status === "SCHEDULED" && <Button size="sm" variant="ghost" onClick={() => setClosing(true)}>Record outcome</Button>}
      {iv.feedback.map((fb) => <span key={fb.id} className="w-full pl-4 text-muted">“{fb.strengths || fb.concerns}”{fb.given_by && ` — ${fb.given_by}`}</span>)}
      {closing && <CloseInterviewDialog iv={iv} onClose={() => setClosing(false)} onDone={onChange} />}
    </li>
  );
}

function CloseInterviewDialog({ iv, onClose, onDone }: { iv: InterviewMini; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState({ status: "COMPLETED", result: "PASSED", reason: "", strengths: "", concerns: "", given_by: "" });
  const [errors, setErrors] = useState<Errors>({});
  const m = useMutation({
    mutationFn: async () => {
      await api.post(`/recruitment/interviews/${iv.id}/close`, { status: f.status, result: f.result, reason: f.reason });
      if (f.status === "COMPLETED" && (f.strengths.trim() || f.concerns.trim())) {
        await api.post(`/recruitment/interviews/${iv.id}/feedback`, { source: "EMPLOYER", given_by: f.given_by, strengths: f.strengths, concerns: f.concerns });
      }
    },
    onSuccess: () => { toast.success("Outcome recorded"); onDone(); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title={`${iv.title || `Round ${iv.round}`}: outcome`} size="sm"
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={() => m.mutate()}>Save</Button></>}>
      <div className="flex flex-col gap-3">
        <Field label="What happened"><Select value={f.status} onChange={set("status")}><option value="COMPLETED">It took place</option><option value="NO_SHOW">Candidate didn&apos;t attend</option><option value="CANCELLED">Cancelled</option></Select></Field>
        {f.status === "COMPLETED" ? <>
          <Field label="Result" error={errors.result}><Select value={f.result} onChange={set("result")}><option value="PASSED">Cleared</option><option value="FAILED">Not cleared</option><option value="ON_HOLD">On hold</option><option value="">Awaiting result</option></Select></Field>
          <Field label="Employer feedback: strengths"><Textarea rows={2} value={f.strengths} onChange={set("strengths")} /></Field>
          <Field label="Concerns"><Textarea rows={2} value={f.concerns} onChange={set("concerns")} /></Field>
          <Field label="Feedback from"><Input value={f.given_by} onChange={set("given_by")} /></Field>
        </> : <Field label="Why?" required error={errors.reason}><Textarea rows={2} value={f.reason} onChange={set("reason")} /></Field>}
        {(errors.status || (errors.detail && Object.keys(errors).length === 1)) && <p className="text-[13px] text-danger-fg">{errors.status || errors.detail}</p>}
      </div>
    </Dialog>
  );
}

function JoinDialog({ app, onClose, onDone }: { app: Application; onClose: () => void; onDone: () => void }) {
  const [joined, setJoined] = useState("");
  const [errors, setErrors] = useState<Errors>({});
  const m = useMutation({
    mutationFn: () => api.post<Application>(`/recruitment/applications/${app.id}/join`, { joined_on: joined || null }),
    onSuccess: () => { toast.success(`${app.candidate.name} has joined ${app.vacancy.employer.name}`); onDone(); onClose(); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()} title="Record joining" size="sm"
      description="Creates the placement, its follow-up check-ins and the placement fee; other open applications are withdrawn."
      footer={<><Button onClick={onClose}>Cancel</Button><Button variant="primary" loading={m.isPending} onClick={() => m.mutate()}>Record joining</Button></>}>
      <Field label="Joined on" hint="Leave empty for today" error={errors.joined_on}><Input type="date" value={joined} onChange={(e) => setJoined(e.target.value)} /></Field>
      {errors.detail && !errors.joined_on && <p className="mt-3 text-[13px] text-danger-fg">{errors.detail}</p>}
    </Dialog>
  );
}
