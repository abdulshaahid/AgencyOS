"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BuildingsIcon, CaretDownIcon, CaretRightIcon, GraduationCapIcon, PencilSimpleIcon, PlusIcon, UsersThreeIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { useDepartments, useOnChange, usePeoplePicker } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { BusinessUnit, Organisation, OrgHead, OrgTree, OrgTreeTeam, Team } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { Section } from "@/features/settings/section";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export default function OrganisationPage() {
  return <RequireCapability cap="view_org"><Organisation_ /></RequireCapability>;
}

function Organisation_() {
  const me = useMe();
  const tree = useQuery({ queryKey: ["org-tree"], queryFn: () => api.get<OrgTree>("/organisation/tree") });
  const canEditOrg = hasPermission(me, "org.edit", "all");
  const canChange = hasPermission(me, "org.create");
  const [unit, setUnit] = useState<{ kind: "bu" | "team"; departmentId?: number; record?: BusinessUnit | Team } | null>(null);

  return (
    <div className="flex flex-col gap-12">
      <OrgDetails editable={canEditOrg} />
      <Section title="Organisation chart" description="Departments, their business units and teams. Records are scoped along these lines."
        action={canChange && <>
          <Button size="sm" variant="ghost" onClick={() => setUnit({ kind: "bu" })}><PlusIcon /> Business unit</Button>
          <Button size="sm" variant="ghost" onClick={() => setUnit({ kind: "team" })}><PlusIcon /> Team</Button>
          <Link href="/departments"><Button size="sm" variant="ghost"><BuildingsIcon /> Departments</Button></Link>
        </>}>
        {!tree.data ? <Skeleton className="h-64" /> : (
          <div className="flex flex-col">
            {tree.data.departments.map((d) => (
              <DeptNode key={d.id} d={d} canChange={canChange}
                onEditUnit={(id) => api.get<BusinessUnit>(`/business-units/${id}`).then((record) => setUnit({ kind: "bu", record }))}
                onEditTeam={(id) => api.get<Team>(`/teams/${id}`).then((record) => setUnit({ kind: "team", record }))} />
            ))}
          </div>
        )}
      </Section>
      <UnitDialog state={unit} onClose={() => setUnit(null)} />
    </div>
  );
}

function Head({ h, label }: { h: OrgHead | null; label: string }) {
  if (!h) return <span className="text-[12px] text-subtle">No {label}</span>;
  return <Link href={`/people/${h.id}`} className="flex items-center gap-1.5 rounded-md px-1 text-[13px] hover-fill"><Avatar user={h} size="xs" />{h.full_name}</Link>;
}

function TeamRow({ t, depth, canChange, onEdit }: { t: OrgTreeTeam; depth: number; canChange: boolean; onEdit: (id: number) => void }) {
  return (
    <div className="group flex min-h-[32px] items-center gap-2 rounded-md pr-1 hover-fill" style={{ paddingLeft: depth * 24 + 4 }}>
      <UsersThreeIcon className="size-4 shrink-0 text-subtle" />
      <span className="min-w-0 flex-1 truncate text-[14px]">{t.name}</span>
      <Head h={t.lead} label="lead" />
      <span className="w-16 text-right text-[12px] text-muted tabular">{t.headcount} people</span>
      {canChange && <Button size="icon-sm" variant="ghost" aria-label={`Edit ${t.name}`} className="opacity-0 group-hover:opacity-100" onClick={() => onEdit(t.id)}><PencilSimpleIcon /></Button>}
    </div>
  );
}

function DeptNode({ d, canChange, onEditUnit, onEditTeam }: {
  d: OrgTree["departments"][number]; canChange: boolean; onEditUnit: (id: number) => void; onEditTeam: (id: number) => void;
}) {
  const [open, setOpen] = useState(true);
  return (
    <div className="border-b border-[var(--border)] py-1 last:border-0">
      <div className="flex min-h-[36px] items-center gap-2 rounded-md pr-1 hover-fill">
        <button type="button" aria-expanded={open} aria-label={open ? "Collapse" : "Expand"} onClick={() => setOpen(!open)} className="flex size-6 items-center justify-center rounded text-subtle hover:bg-hover">
          {open ? <CaretDownIcon className="size-3.5" /> : <CaretRightIcon className="size-3.5" />}
        </button>
        <BuildingsIcon className="size-[18px] shrink-0 text-muted" />
        <span className="min-w-0 flex-1 truncate text-[14px] font-medium">{d.name}</span>
        {d.kind === "CENTRAL" && <Badge tone="slate">Central</Badge>}
        <Head h={d.head} label="head" />
        <span className="w-16 text-right text-[12px] text-muted tabular">{d.headcount} people</span>
        <span className="w-6" />
      </div>
      {open && (
        <div>
          {d.business_units.map((b) => (
            <div key={b.id}>
              <div className="group flex min-h-[32px] items-center gap-2 rounded-md pr-1 hover-fill" style={{ paddingLeft: 28 }}>
                {b.kind === "ACADEMY" ? <GraduationCapIcon className="size-4 shrink-0 text-subtle" /> : <BuildingsIcon className="size-4 shrink-0 text-subtle" />}
                <span className="min-w-0 flex-1 truncate text-[14px]">{b.name}</span>
                <Badge tone={b.kind === "ACADEMY" ? "violet" : "neutral"}>{b.kind === "ACADEMY" ? "Academy" : "Business unit"}</Badge>
                <Head h={b.head} label="head" />
                <span className="w-16 text-right text-[12px] text-muted tabular">{b.headcount} people</span>
                {canChange && <Button size="icon-sm" variant="ghost" aria-label={`Edit ${b.name}`} className="opacity-0 group-hover:opacity-100" onClick={() => onEditUnit(b.id)}><PencilSimpleIcon /></Button>}
              </div>
              {b.teams.map((t) => <TeamRow key={t.id} t={t} depth={2} canChange={canChange} onEdit={onEditTeam} />)}
            </div>
          ))}
          {d.teams.map((t) => <TeamRow key={t.id} t={t} depth={1} canChange={canChange} onEdit={onEditTeam} />)}
        </div>
      )}
    </div>
  );
}

function OrgDetails({ editable }: { editable: boolean }) {
  const qc = useQueryClient();
  const org = useQuery({ queryKey: ["organisation"], queryFn: () => api.get<Organisation>("/organisation") });
  const [f, setF] = useState<Organisation | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useOnChange(org.data?.id, () => setF(org.data ?? null));
  const save = useMutation({
    mutationFn: () => api.patch<Organisation>("/organisation", f),
    meta: { form: true },
    onSuccess: (d) => { toast.success("Organisation saved"); setErrors({}); qc.setQueryData(["organisation"], d); qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });
  if (!f) return <Skeleton className="h-40" />;
  const set = (k: keyof Organisation) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: k === "fy_start_month" ? Number(e.target.value) : e.target.value });
  return (
    <Section title="Organisation details" description="Used on invoices, reports and for GST.">
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Display name" error={errors.name}><Input value={f.name} onChange={set("name")} disabled={!editable} /></Field>
        <Field label="Legal name" error={errors.legal_name}><Input value={f.legal_name} onChange={set("legal_name")} disabled={!editable} /></Field>
        <Field label="GSTIN" error={errors.gstin} hint="15 characters, e.g. 32AAACF1234A1Z5"><Input value={f.gstin} onChange={set("gstin")} disabled={!editable} className="font-mono uppercase" /></Field>
        <Field label="GST state code" error={errors.state_code}><Input value={f.state_code} onChange={set("state_code")} disabled={!editable} maxLength={2} /></Field>
        <Field label="Financial year starts" error={errors.fy_start_month}>
          <Select value={f.fy_start_month} onChange={set("fy_start_month")} disabled={!editable}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</Select>
        </Field>
        <Field label="Currency · time zone"><Input value={`${f.currency} · ${f.timezone}`} disabled /></Field>
        {editable && <div className="sm:col-span-2"><Button size="sm" variant="primary" type="submit" loading={save.isPending}>Save</Button></div>}
      </form>
    </Section>
  );
}

function UnitDialog({ state, onClose }: { state: { kind: "bu" | "team"; record?: BusinessUnit | Team } | null; onClose: () => void }) {
  const qc = useQueryClient();
  const depts = useDepartments();
  const bus = useQuery({ queryKey: ["business-units"], queryFn: () => api.get<BusinessUnit[]>("/business-units"), enabled: !!state });
  const people = usePeoplePicker();
  const blank = { name: "", code: "", kind: "SERVICE", department_id: "", business_unit_id: "", person_id: "" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const isBu = state?.kind === "bu";
  const rec = state?.record;
  useOnChange(state, () => {
    setErrors({});
    if (!rec) return setF(blank);
    if (isBu) {
      const b = rec as BusinessUnit;
      setF({ ...blank, name: b.name, code: b.code, kind: b.kind, department_id: String(b.department_id), person_id: b.head ? String(b.head.id) : "" });
    } else {
      const t = rec as Team;
      setF({ ...blank, name: t.name, department_id: String(t.department_id), business_unit_id: t.business_unit_id ? String(t.business_unit_id) : "", person_id: t.lead ? String(t.lead.id) : "" });
    }
  });
  const save = useMutation({
    mutationFn: () => {
      const body = isBu
        ? { name: f.name, code: f.code, kind: f.kind, department_id: Number(f.department_id) || null, head_id: f.person_id ? Number(f.person_id) : null }
        : { name: f.name, department_id: Number(f.department_id) || null, business_unit_id: f.business_unit_id ? Number(f.business_unit_id) : null, lead_id: f.person_id ? Number(f.person_id) : null };
      const path = isBu ? "/business-units" : "/teams";
      return rec ? api.patch(`${path}/${rec.id}`, body) : api.post(path, body);
    },
    meta: { form: true },
    onSuccess: () => {
      toast.success("Saved");
      ["org-tree", "business-units", "teams", "departments"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      onClose();
    },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value });
  const dept = Number(f.department_id) || null;
  return (
    <Dialog open={!!state} onOpenChange={(o) => !o && onClose()} title={`${rec ? "Edit" : "New"} ${isBu ? "business unit" : "team"}`}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Name" required error={errors.name}><Input autoFocus value={f.name} onChange={set("name")} /></Field>
        {isBu && <Field label="Code" required error={errors.code}><Input value={f.code} onChange={set("code")} className="uppercase" /></Field>}
        <Field label="Department" required error={errors.department_id}>
          <Select value={f.department_id} onChange={(e) => setF({ ...f, department_id: e.target.value, business_unit_id: "" })}>
            <option value="">Choose…</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
        </Field>
        {isBu ? (
          <Field label="Kind"><Select value={f.kind} onChange={set("kind")}>
            <option value="SERVICE">Service line</option><option value="ACADEMY">Academy</option><option value="CONSULTANCY">Consultancy</option><option value="SUPPORT">Support function</option>
          </Select></Field>
        ) : (
          <Field label="Business unit" error={errors.business_unit_id}><Select value={f.business_unit_id} onChange={set("business_unit_id")} disabled={!dept}>
            <option value="">None</option>{bus.data?.filter((b) => b.department_id === dept).map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </Select></Field>
        )}
        <Field label={isBu ? "Head" : "Team lead"} hint={isBu ? undefined : "Leads see and approve their team's records"}>
          <Select value={f.person_id} onChange={set("person_id")}><option value="">None</option>{people.data?.map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</Select>
        </Field>
      </div>
    </Dialog>
  );
}
