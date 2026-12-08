"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { WarningIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { useCrmMeta, LEAD_PRIORITY, type Lead, type LeadPriority } from "@/lib/crm";
import { useBusinessUnits, useDebounced, useDepartments, useOnChange, usePeoplePicker } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { fromLocalInput } from "./bits";

interface Dupes { visible: { id: number; code: string; name: string; status: string; department: string | null; business_unit: string | null; owner: string | null }[]; hidden_count: number; in_departments?: string[] }

const blank = {
  name: "", phone: "", email: "", company: "", city: "", interest: "", department_id: "", business_unit_id: "", source_id: "",
  owner_id: "", expected_revenue: "", priority: "MEDIUM" as LeadPriority, next_action: "", next_follow_up_at: "", notes: "",
};

/** New lead. Checks for the same phone/email as you type; a duplicate in the same department needs a deliberate override. */
export function LeadFormDialog({ open, onOpenChange, defaults }: { open: boolean; onOpenChange: (o: boolean) => void; defaults?: Partial<typeof blank> }) {
  const me = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const meta = useCrmMeta(open);
  const depts = useDepartments();
  const units = useBusinessUnits();
  const people = usePeoplePicker("leads.view");
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [conflict, setConflict] = useState<Dupes | null>(null);
  const canAssign = !!meta.data?.can.assign;
  const seeRevenue = me.fields_access["leads.expected_revenue"] === "edit";
  // Central functions (Central Sales) raise leads for any division; others for their own department.
  const central = hasPermission(me, "leads.transfer", "all") || !!me.permissions["marketing.view"];

  useOnChange(open ? "open" : null, () => {
    setErrors({});
    setConflict(null);
    setF({ ...blank, department_id: me.department ? String(me.department.id) : "", business_unit_id: me.business_unit ? String(me.business_unit.id) : "", ...defaults });
  });

  const phone = useDebounced(f.phone, 400);
  const email = useDebounced(f.email, 400);
  const live = useQuery({
    queryKey: ["lead-dupes", phone, email],
    queryFn: () => api.get<Dupes>("/crm/leads/duplicates", { phone, email }),
    enabled: open && (phone.replace(/\D/g, "").length >= 8 || /.+@.+\..+/.test(email)),
  });

  const save = useMutation({
    mutationFn: (allow: boolean) => api.post<Lead>("/crm/leads", {
      name: f.name, phone: f.phone, email: f.email, company: f.company, city: f.city, interest: f.interest, notes: f.notes,
      department_id: f.department_id ? Number(f.department_id) : null,
      business_unit_id: f.business_unit_id ? Number(f.business_unit_id) : null,
      source_id: f.source_id ? Number(f.source_id) : null,
      ...(f.owner_id ? { owner_id: Number(f.owner_id) } : {}),
      ...(seeRevenue && f.expected_revenue ? { expected_revenue: f.expected_revenue } : {}),
      priority: f.priority,
      ...(f.next_follow_up_at ? { next_follow_up_at: fromLocalInput(f.next_follow_up_at), next_action: f.next_action || "Follow up" } : {}),
      allow_duplicate: allow,
    }),
    meta: { form: true },
    onSuccess: (lead) => {
      toast.success(`${lead.code} created${lead.owner ? ` · assigned to ${lead.owner.full_name}` : ""}`);
      qc.invalidateQueries({ queryKey: ["leads"] });
      onOpenChange(false);
      router.push(`/leads/${lead.id}`);
    },
    onError: (e) => {
      if (!(e instanceof ApiError)) return;
      if (e.status === 409 && e.code === "duplicate_lead") setConflict(e.body.duplicates as Dupes);
      setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]])));
    },
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const deptUnits = (units.data ?? []).filter((u) => String(u.department_id) === f.department_id);
  const deptOptions = (depts.data ?? []).filter((d) => central || d.id === me.department?.id || me.permissions["leads.create"] === "all");
  const dupes = conflict ?? live.data;
  const hasDupes = !!dupes && (dupes.visible.length > 0 || dupes.hidden_count > 0);

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New lead" size="lg"
      footer={<>
        <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
        {conflict && <Button onClick={() => save.mutate(true)} loading={save.isPending}>Create anyway</Button>}
        {!conflict && <Button variant="primary" type="submit" form="lead-form" loading={save.isPending}>Create lead</Button>}
      </>}>
      <form id="lead-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(false); }}>
        <Field label="Name" required error={errors.name}><Input autoFocus value={f.name} onChange={set("name")} placeholder="Customer, student or candidate" /></Field>
        <Field label="Phone" error={errors.phone} hint="Phone or email is required"><Input inputMode="tel" value={f.phone} onChange={set("phone")} placeholder="+91 98450 12345" /></Field>
        <Field label="Email" error={errors.email}><Input type="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Company" error={errors.company}><Input value={f.company} onChange={set("company")} /></Field>
        {hasDupes && (
          <Callout className="sm:col-span-2" tone={conflict ? "red" : "yellow"} icon={<WarningIcon />}>
            <p className="font-medium">{conflict ? "An open lead with this phone or email already exists here" : "We've seen this person before"}</p>
            <ul className="mt-1 flex flex-col gap-0.5 text-[13px]">
              {dupes!.visible.map((d) => (
                <li key={d.id}>
                  <a className="underline decoration-[var(--border-strong)] underline-offset-2" href={`/leads/${d.id}`} target="_blank" rel="noreferrer">{d.code} {d.name}</a>
                  <span className="text-muted"> · {[d.business_unit || d.department, d.owner ?? "Unassigned", d.status.toLowerCase()].filter(Boolean).join(" · ")}</span>
                </li>
              ))}
              {dupes!.hidden_count > 0 && <li className="text-muted">{dupes!.hidden_count} more in {dupes!.in_departments?.join(", ") || "other divisions"} you can&apos;t open.</li>}
            </ul>
            {conflict && <p className="mt-1.5 text-[13px] text-muted">Open the existing lead instead, or create a separate one if this is a genuinely new enquiry.</p>}
          </Callout>
        )}
        <Field label="Department" required error={errors.department_id}>
          <Select value={f.department_id} onChange={(e) => setF((s) => ({ ...s, department_id: e.target.value, business_unit_id: "" }))}>
            <option value="">Choose…</option>
            {deptOptions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
        </Field>
        <Field label="Business unit" error={errors.business_unit_id}>
          <Select value={f.business_unit_id} onChange={set("business_unit_id")} disabled={!deptUnits.length}>
            <option value="">{deptUnits.length ? "Department-wide" : "—"}</option>
            {deptUnits.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
          </Select>
        </Field>
        <Field label="Interested in" error={errors.interest}><Input value={f.interest} onChange={set("interest")} placeholder="Course, service or job" /></Field>
        <Field label="City" error={errors.city}><Input value={f.city} onChange={set("city")} /></Field>
        <Field label="Source" error={errors.source_id}>
          <Select value={f.source_id} onChange={set("source_id")}>
            <option value="">Unknown</option>
            {meta.data?.sources.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
        </Field>
        <Field label="Priority">
          <Select value={f.priority} onChange={set("priority")}>{(Object.keys(LEAD_PRIORITY) as LeadPriority[]).map((p) => <option key={p} value={p}>{LEAD_PRIORITY[p].label}</option>)}</Select>
        </Field>
        {canAssign && (
          <Field label="Assign to" error={errors.owner_id} hint="Leave empty to route by the distribution rules">
            <Select value={f.owner_id} onChange={set("owner_id")}>
              <option value="">Automatic</option>
              {people.data?.map((p) => <option key={p.id} value={p.id}>{p.full_name}{p.role_name ? ` · ${p.role_name}` : ""}</option>)}
            </Select>
          </Field>
        )}
        {seeRevenue && <Field label="Expected revenue (₹)" error={errors.expected_revenue}><Input inputMode="decimal" value={f.expected_revenue} onChange={set("expected_revenue")} /></Field>}
        <Field label="Next action" hint="Defaults to “First contact” within the SLA"><Input value={f.next_action} onChange={set("next_action")} placeholder="Call to book a demo" /></Field>
        <Field label="Next follow-up" error={errors.next_follow_up_at}><Input type="datetime-local" value={f.next_follow_up_at} onChange={set("next_follow_up_at")} /></Field>
        <Field label="Notes" className="sm:col-span-2"><Textarea rows={3} value={f.notes} onChange={set("notes")} /></Field>
      </form>
    </Dialog>
  );
}
