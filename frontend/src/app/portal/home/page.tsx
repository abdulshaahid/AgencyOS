"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { DownloadSimpleIcon, SignOutIcon, UploadSimpleIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { ApiError, errorMessage } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import { portal, portalToken, setPortalToken } from "@/lib/portal";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

interface Me { name: string; email: string; phone: string; client: string | null; has: { invoices: boolean; fees: boolean; jobs: boolean; admissions: boolean } }
interface Inv { id: number; number: string; kind: string; date: string; due_date: string | null; total: string; balance: string; status: string; status_label: string; payable: boolean }
interface Fee { id: number; course: string; academy: string; batch: string | null; status: string; fee: string; balance: string; installments: { id: number; number: number; due_date: string; amount: string; paid: string; status: string; status_label: string; payable: boolean }[] }
interface Cert { id: number; number: string; course: string; issued_on: string; grade: string; verify_url: string }
interface Apps { jobs: { id: number; title: string; location: string; stage_label: string; updated: string }[]; admissions: { id: number; program: string; institution: string; intake: string; status_label: string; offer_expires_on: string | null }[]; visas: { number: string; country: string; type: string; status_label: string; appointment_at: string | null; decision_on: string | null }[] }
interface Doc { kind: "candidate" | "applicant"; id: number; name: string; required: boolean; status: string; status_label: string; has_file: boolean; rejection_reason: string; uploadable: boolean }

const TONE: Record<string, "green" | "amber" | "red" | "neutral" | "blue"> = { PAID: "green", VERIFIED: "green", RECEIVED: "blue", PARTIAL: "amber", OVERDUE: "red", REJECTED: "red", EXPIRED: "red", PENDING: "amber", WAIVED: "neutral" };

/** The customer's home: everything they have with us, read-only, plus paying and uploading. */
export default function PortalHome() {
  const router = useRouter();
  const qc = useQueryClient();
  const [ready] = useState(() => typeof window !== "undefined" && !!portalToken());
  useEffect(() => { if (!portalToken()) router.replace("/portal"); }, [router]);
  const me = useQuery({ queryKey: ["portal", "me"], queryFn: () => portal.get<Me>("/portal/me"), enabled: ready, retry: false });
  useEffect(() => {
    if (me.error instanceof ApiError && (me.error.status === 401 || me.error.status === 403)) { setPortalToken(null); router.replace("/portal"); }
  }, [me.error, router]);
  const out = useMutation({
    mutationFn: () => portal.post("/portal/auth/logout"),
    onSettled: () => { setPortalToken(null); qc.removeQueries({ queryKey: ["portal"] }); router.replace("/portal"); },
  });
  const [tab, setTab] = useState("");
  if (!me.data) return me.isError && !(me.error instanceof ApiError && me.error.status === 401) ? <EmptyState title="Couldn't load your account" description={errorMessage(me.error)} /> : <Skeleton className="m-8 h-64" />;
  const m = me.data;
  const tabs = [
    ...(m.has.invoices ? [{ value: "invoices", label: "Invoices" }] : []),
    ...(m.has.fees ? [{ value: "fees", label: "Fees" }, { value: "certificates", label: "Certificates" }] : []),
    ...(m.has.jobs || m.has.admissions ? [{ value: "applications", label: "Applications" }, { value: "documents", label: "Documents" }] : []),
  ];
  const active = tab || tabs[0]?.value || "";
  return (
    <div className="mx-auto max-w-[960px] px-5 py-8 sm:px-8">
      <div className="mb-6 flex items-start justify-between gap-4">
        <div>
          <p className="text-[12px] font-medium tracking-wide text-subtle uppercase">Customer portal</p>
          <h1 className="mt-1 text-[28px] font-bold sm:text-[32px]">Hello, {m.name.split(" ")[0]}</h1>
          <p className="text-[14px] text-muted">{[m.client, m.email].filter(Boolean).join(" · ")}</p>
        </div>
        <Button variant="ghost" loading={out.isPending} onClick={() => out.mutate()}><SignOutIcon /> Sign out</Button>
      </div>
      {tabs.length === 0 ? <EmptyState title="Nothing here yet" description="When we raise an invoice or open an application for you, it shows up here." /> : (
        <>
          <Tabs value={active} onValueChange={setTab} items={tabs} className="mb-5" />
          {active === "invoices" && <Invoices />}
          {active === "fees" && <Fees />}
          {active === "certificates" && <Certificates />}
          {active === "applications" && <Applications />}
          {active === "documents" && <Documents />}
        </>
      )}
    </div>
  );
}

function usePay() {
  return useMutation({
    mutationFn: (path: string) => portal.post<{ url: string }>(path),
    onSuccess: (r) => { window.location.href = r.url; },
  });
}

function Invoices() {
  const q = useQuery({ queryKey: ["portal", "invoices"], queryFn: () => portal.get<{ results: Inv[] }>("/portal/invoices") });
  const pay = usePay();
  if (!q.data) return <Skeleton className="h-40" />;
  if (!q.data.results.length) return <EmptyState title="No invoices" />;
  return (
    <Table hide={{ sm: [2, 4] }}>
      <thead><tr><Th>Invoice</Th><Th>Date</Th><Th>Due</Th><Th align="right">Total</Th><Th align="right">Balance</Th><Th>Status</Th><Th /></tr></thead>
      <tbody>{q.data.results.map((i) => (
        <Tr key={i.id}>
          <Td className="font-medium">{i.number}{i.kind !== "INVOICE" && <div className="text-[12px] font-normal text-subtle">Credit note</div>}</Td>
          <Td className="text-muted">{fmtDate(i.date, "d MMM yy")}</Td><Td className="text-muted">{i.due_date ? fmtDate(i.due_date, "d MMM yy") : "—"}</Td>
          <Td align="right" className="tabular">{formatINR(i.total)}</Td><Td align="right" className="tabular font-medium">{formatINR(i.balance)}</Td>
          <Td><Badge tone={TONE[i.status] ?? "neutral"}>{i.status_label}</Badge></Td>
          <Td align="right"><div className="flex justify-end gap-1">
            <Button size="sm" variant="ghost" onClick={() => portal.open(`/portal/invoices/${i.id}/pdf`).catch((e) => toast.error(errorMessage(e)))}><DownloadSimpleIcon /> PDF</Button>
            {i.payable && <Button size="sm" variant="primary" loading={pay.isPending && pay.variables === `/portal/invoices/${i.id}/pay`} onClick={() => pay.mutate(`/portal/invoices/${i.id}/pay`)}>Pay</Button>}
          </div></Td>
        </Tr>
      ))}</tbody>
    </Table>
  );
}

function Fees() {
  const q = useQuery({ queryKey: ["portal", "fees"], queryFn: () => portal.get<{ results: Fee[] }>("/portal/fees") });
  const pay = usePay();
  if (!q.data) return <Skeleton className="h-40" />;
  if (!q.data.results.length) return <EmptyState title="No courses" />;
  return (
    <div className="space-y-8">{q.data.results.map((e) => (
      <section key={e.id}>
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-[17px] font-semibold">{e.course} <span className="text-[14px] font-normal text-muted">· {e.academy}{e.batch && ` · ${e.batch}`}</span></h2>
          <span className="text-[14px] text-muted">Fee {formatINR(e.fee)} · <span className="font-medium text-foreground">{formatINR(e.balance)} to pay</span></span>
        </div>
        <Table>
          <thead><tr><Th>Instalment</Th><Th>Due</Th><Th align="right">Amount</Th><Th align="right">Paid</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>{e.installments.map((i) => (
            <Tr key={i.id}>
              <Td>#{i.number}</Td><Td className="text-muted">{fmtDate(i.due_date, "d MMM yy")}</Td>
              <Td align="right" className="tabular">{formatINR(i.amount)}</Td><Td align="right" className="tabular text-muted">{formatINR(i.paid)}</Td>
              <Td><Badge tone={TONE[i.status] ?? "neutral"}>{i.status_label}</Badge></Td>
              <Td align="right">{i.payable && <Button size="sm" variant="primary" loading={pay.isPending && pay.variables === `/portal/fees/${i.id}/pay`} onClick={() => pay.mutate(`/portal/fees/${i.id}/pay`)}>Pay</Button>}</Td>
            </Tr>
          ))}</tbody>
        </Table>
      </section>
    ))}</div>
  );
}

function Certificates() {
  const q = useQuery({ queryKey: ["portal", "certificates"], queryFn: () => portal.get<{ results: Cert[] }>("/portal/certificates") });
  if (!q.data) return <Skeleton className="h-40" />;
  if (!q.data.results.length) return <EmptyState title="No certificates yet" description="Your certificate appears here once your course is completed." />;
  return (
    <Table>
      <thead><tr><Th>Course</Th><Th>Number</Th><Th>Issued</Th><Th /></tr></thead>
      <tbody>{q.data.results.map((c) => (
        <Tr key={c.id}>
          <Td className="font-medium">{c.course}{c.grade && <span className="text-muted"> · {c.grade}</span>}</Td><Td className="font-mono text-[13px]">{c.number}</Td><Td className="text-muted">{fmtDate(c.issued_on)}</Td>
          <Td align="right"><div className="flex justify-end gap-1"><a href={c.verify_url} target="_blank" rel="noreferrer"><Button size="sm" variant="ghost">Verify link</Button></a><Button size="sm" onClick={() => portal.open(`/portal/certificates/${c.id}/pdf`).catch((e) => toast.error(errorMessage(e)))}><DownloadSimpleIcon /> PDF</Button></div></Td>
        </Tr>
      ))}</tbody>
    </Table>
  );
}

function Applications() {
  const q = useQuery({ queryKey: ["portal", "applications"], queryFn: () => portal.get<Apps>("/portal/applications") });
  const a = q.data;
  if (!a) return <Skeleton className="h-40" />;
  if (!a.jobs.length && !a.admissions.length && !a.visas.length) return <EmptyState title="No applications yet" />;
  return (
    <div className="space-y-8">
      {a.jobs.length > 0 && <section><h2 className="mb-2 text-[16px] font-semibold">Jobs</h2><Table><thead><tr><Th>Position</Th><Th>Where</Th><Th>Stage</Th><Th>Updated</Th></tr></thead><tbody>{a.jobs.map((j) => <Tr key={j.id}><Td className="font-medium">{j.title}</Td><Td className="text-muted">{j.location || "—"}</Td><Td><Badge tone="blue">{j.stage_label}</Badge></Td><Td className="text-muted">{fmtDate(j.updated, "d MMM yy")}</Td></Tr>)}</tbody></Table></section>}
      {a.admissions.length > 0 && <section><h2 className="mb-2 text-[16px] font-semibold">Study abroad</h2><Table><thead><tr><Th>Programme</Th><Th>Institution</Th><Th>Intake</Th><Th>Status</Th></tr></thead><tbody>{a.admissions.map((x) => <Tr key={x.id}><Td className="font-medium">{x.program}</Td><Td className="text-muted">{x.institution}</Td><Td className="text-muted">{x.intake}</Td><Td><Badge tone="blue">{x.status_label}</Badge>{x.offer_expires_on && <div className="text-[12px] text-subtle">Offer valid till {fmtDate(x.offer_expires_on, "d MMM")}</div>}</Td></Tr>)}</tbody></Table></section>}
      {a.visas.length > 0 && <section><h2 className="mb-2 text-[16px] font-semibold">Visas</h2><Table><thead><tr><Th>Case</Th><Th>Country</Th><Th>Status</Th><Th>Appointment</Th></tr></thead><tbody>{a.visas.map((v) => <Tr key={v.number}><Td className="font-medium">{v.number}<div className="text-[12px] font-normal text-subtle">{v.type}</div></Td><Td className="text-muted">{v.country}</Td><Td><Badge tone="blue">{v.status_label}</Badge></Td><Td className="text-muted">{v.appointment_at ? fmtDate(v.appointment_at, "d MMM yy, HH:mm") : "—"}</Td></Tr>)}</tbody></Table></section>}
    </div>
  );
}

function Documents() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["portal", "documents"], queryFn: () => portal.get<{ results: Doc[] }>("/portal/documents") });
  const input = useRef<HTMLInputElement>(null);
  const [target, setTarget] = useState<Doc | null>(null);
  const up = useMutation({
    mutationFn: ({ d, file }: { d: Doc; file: File }) => portal.upload(`/portal/documents/${d.kind}/${d.id}/upload`, file),
    onSuccess: () => { toast.success("Uploaded. We'll check it and let you know."); qc.invalidateQueries({ queryKey: ["portal", "documents"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!q.data) return <Skeleton className="h-40" />;
  if (!q.data.results.length) return <EmptyState title="No documents requested" />;
  return (
    <>
      <input ref={input} type="file" className="hidden" accept=".pdf,.jpg,.jpeg,.png,.doc,.docx" onChange={(e) => { const f = e.target.files?.[0]; if (f && target) up.mutate({ d: target, file: f }); e.target.value = ""; }} />
      <Table>
        <thead><tr><Th>Document</Th><Th>Status</Th><Th /></tr></thead>
        <tbody>{q.data.results.map((d) => (
          <Tr key={`${d.kind}-${d.id}`}>
            <Td className="font-medium">{d.name}{d.required && <span className="text-danger-fg"> *</span>}{d.rejection_reason && <div className="text-[12px] font-normal text-danger-fg">Not accepted: {d.rejection_reason}</div>}</Td>
            <Td><Badge tone={TONE[d.status] ?? "neutral"}>{d.status_label}</Badge></Td>
            <Td align="right">{d.uploadable && <Button size="sm" loading={up.isPending && up.variables?.d.id === d.id} onClick={() => { setTarget(d); input.current?.click(); }}><UploadSimpleIcon /> Upload</Button>}</Td>
          </Tr>
        ))}</tbody>
      </Table>
      <p className="mt-2 text-[12px] text-subtle">PDF, JPG, PNG or Word files.</p>
    </>
  );
}
