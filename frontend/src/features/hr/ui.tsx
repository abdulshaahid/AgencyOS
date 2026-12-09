"use client";

import { useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { isoDate } from "@/lib/format";
import { useOnChange } from "@/lib/hooks";
import { type Employee, RATING, type Review, type SalaryStructure, SEPARATION_KIND, type Shift, WEEKDAYS } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/input";
import { Tabs } from "@/components/ui/misc";
import { errorsOf, type Errors } from "@/features/it/common";
import { STATES } from "@/features/finance/dialogs";
import { cn } from "@/lib/cn";

/** Section tabs across the HR pages. */
export function HrTabs() {
  const router = useRouter();
  const pathname = usePathname();
  const items = [["/hr", "People"], ["/hr/reviews", "Reviews"], ["/hr/separations", "Separations"], ["/hr/shifts", "Shifts"]];
  const active = [...items].reverse().find(([href]) => pathname === href || pathname.startsWith(href + "/"))?.[0] ?? "/hr";
  return <Tabs value={active} onValueChange={(v) => router.push(v)} items={items.map(([value, label]) => ({ value, label }))} />;
}

export function useShifts(enabled = true) {
  return useQuery({ queryKey: ["hr-shifts"], queryFn: () => api.get<Shift[]>("/hr/shifts"), staleTime: 5 * 60_000, enabled });
}

/** People HR can see, for pickers. */
export function useEmployees(enabled = true) {
  return useQuery({
    queryKey: ["hr-employees", "picker"],
    queryFn: () => api.get<Paginated<Employee>>("/hr/employees", { page_size: 500 }),
    select: (d) => d.results, enabled, staleTime: 60_000,
  });
}

const blank = (v: string | null | undefined) => v ?? "";

/** Edit an HR record. Sensitive groups appear only when the viewer may change them. */
export function ProfileDialog({ open, onOpenChange, employee }: { open: boolean; onOpenChange: (o: boolean) => void; employee: Employee }) {
  const qc = useQueryClient();
  const me = useMe();
  const shifts = useShifts(open);
  const canId = me.fields_access["people.id_documents"] === "edit";
  const canBank = me.fields_access["people.bank_details"] === "edit";
  const canSalary = me.fields_access["people.salary"] === "edit";
  const init = () => ({
    date_of_birth: blank(employee.date_of_birth), gender: employee.gender ?? "", personal_email: blank(employee.personal_email),
    address: blank(employee.address), emergency_contact: blank(employee.emergency_contact), shift_id: employee.shift ? String(employee.shift.id) : "",
    probation_end: blank(employee.probation_end), notice_days: String(employee.notice_days ?? 30),
    pan: "", uan: blank(employee.uan), esi_number: blank(employee.esi_number), pt_state: blank(employee.pt_state), tax_regime: blank(employee.tax_regime),
    bank_name: blank(employee.bank_name), bank_account: "", bank_ifsc: blank(employee.bank_ifsc),
  });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open ? employee.updated_at : null, () => { setF(init()); setErrors({}); });
  const set = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF((s) => ({ ...s, [k]: e.target.value }));
  const save = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = {
        date_of_birth: f.date_of_birth || null, gender: f.gender, personal_email: f.personal_email, address: f.address,
        emergency_contact: f.emergency_contact, shift_id: f.shift_id ? Number(f.shift_id) : null, probation_end: f.probation_end || null,
        notice_days: Number(f.notice_days) || 0,
      };
      if (canId) { body.uan = f.uan; body.esi_number = f.esi_number; if (f.pan) body.pan = f.pan; }
      if (canBank) { body.bank_name = f.bank_name; body.bank_ifsc = f.bank_ifsc; if (f.bank_account) body.bank_account = f.bank_account; }
      if (canSalary) { body.pt_state = f.pt_state; body.tax_regime = f.tax_regime; }
      return api.patch<Employee>(`/hr/employees/${employee.person.id}`, body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["hr-employee"] }); qc.invalidateQueries({ queryKey: ["hr-employees"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={`HR record · ${employee.person.name}`} size="lg"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Date of birth" error={errors.date_of_birth}><Input type="date" value={f.date_of_birth} onChange={set("date_of_birth")} /></Field>
        <Field label="Gender" error={errors.gender}><Select value={f.gender} onChange={set("gender")}><option value="">—</option><option>Female</option><option>Male</option><option>Other</option></Select></Field>
        <Field label="Personal email" error={errors.personal_email}><Input type="email" value={f.personal_email} onChange={set("personal_email")} /></Field>
        <Field label="Emergency contact" error={errors.emergency_contact}><Input value={f.emergency_contact} onChange={set("emergency_contact")} placeholder="Name, relation, phone" /></Field>
        <Field label="Address" error={errors.address} className="sm:col-span-2"><Textarea rows={2} value={f.address} onChange={set("address")} /></Field>
        <Field label="Shift" error={errors.shift_id}><Select value={f.shift_id} onChange={set("shift_id")}><option value="">Default shift</option>{(shifts.data ?? []).filter((s) => s.is_active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
        <Field label="Probation ends" error={errors.probation_end}><Input type="date" value={f.probation_end} onChange={set("probation_end")} /></Field>
        <Field label="Notice period (days)" error={errors.notice_days}><Input type="number" min={0} value={f.notice_days} onChange={set("notice_days")} /></Field>
      </div>
      {canId && (
        <Section title="Statutory IDs">
          <Field label="PAN" error={errors.pan} hint={employee.pan_last4 ? `On file: ••••${employee.pan_last4}. Leave blank to keep.` : undefined}><Input value={f.pan} onChange={set("pan")} placeholder="ABCDE1234F" autoComplete="off" /></Field>
          <Field label="UAN (EPF)" error={errors.uan}><Input value={f.uan} onChange={set("uan")} /></Field>
          <Field label="ESI number" error={errors.esi_number}><Input value={f.esi_number} onChange={set("esi_number")} /></Field>
        </Section>
      )}
      {canBank && (
        <Section title="Salary account">
          <Field label="Bank" error={errors.bank_name}><Input value={f.bank_name} onChange={set("bank_name")} /></Field>
          <Field label="Account number" error={errors.bank_account} hint={employee.bank_account_last4 ? `On file: ••••${employee.bank_account_last4}. Leave blank to keep.` : undefined}><Input value={f.bank_account} onChange={set("bank_account")} autoComplete="off" /></Field>
          <Field label="IFSC" error={errors.bank_ifsc}><Input value={f.bank_ifsc} onChange={set("bank_ifsc")} placeholder="SBIN0001234" /></Field>
        </Section>
      )}
      {canSalary && (
        <Section title="Tax">
          <Field label="Professional tax state" error={errors.pt_state}><Select value={f.pt_state} onChange={set("pt_state")}>{Object.entries(STATES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          <Field label="Income tax regime" error={errors.tax_regime}><Select value={f.tax_regime} onChange={set("tax_regime")}><option value="NEW">New regime</option><option value="OLD">Old regime</option></Select></Field>
        </Section>
      )}
    </Dialog>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mt-5">
      <h3 className="mb-2 text-[14px] font-semibold">{title}</h3>
      <div className="grid gap-3 sm:grid-cols-3">{children}</div>
    </div>
  );
}

/** A new salary structure: saved as a draft or sent straight for approval. */
export function SalaryDialog({ open, onOpenChange, userId, current }: { open: boolean; onOpenChange: (o: boolean) => void; userId: number; current: SalaryStructure | null }) {
  const qc = useQueryClient();
  const init = () => ({
    effective_from: isoDate(new Date(new Date().getFullYear(), new Date().getMonth() + 1, 1)),
    basic: current?.basic ?? "", hra: current?.hra ?? "", special_allowance: current?.special_allowance ?? "", other_allowances: current?.other_allowances ?? "0",
    pf_enabled: current?.pf_enabled ?? true, esi_enabled: current?.esi_enabled ?? false, monthly_tds: current?.monthly_tds ?? "", other_deductions: current?.other_deductions ?? "0", note: "",
  });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open, () => { if (open) { setF(init()); setErrors({}); } });
  const n = (v: string) => Number(v) || 0;
  const gross = n(f.basic) + n(f.hra) + n(f.special_allowance) + n(f.other_allowances);
  const save = useMutation({
    mutationFn: (submit: boolean) => api.post(`/hr/employees/${userId}/salary`, { ...f, monthly_tds: f.monthly_tds === "" ? null : f.monthly_tds, submit }),
    meta: { form: true },
    onSuccess: (_d, submit) => { toast.success(submit ? "Sent for approval" : "Saved as draft"); qc.invalidateQueries({ queryKey: ["hr-salary", userId] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const s = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="New salary structure" description="Monthly amounts. It takes effect once approved."
      footer={<><Button variant="secondary" loading={save.isPending && save.variables === false} onClick={() => save.mutate(false)}>Save draft</Button><Button variant="primary" loading={save.isPending && save.variables === true} onClick={() => save.mutate(true)}>Send for approval</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Effective from" required error={errors.effective_from} className="sm:col-span-2"><Input type="date" value={f.effective_from} onChange={s("effective_from")} /></Field>
        <Field label="Basic" required error={errors.basic}><Input type="number" min={0} value={f.basic} onChange={s("basic")} /></Field>
        <Field label="HRA" error={errors.hra}><Input type="number" min={0} value={f.hra} onChange={s("hra")} /></Field>
        <Field label="Special allowance" error={errors.special_allowance}><Input type="number" min={0} value={f.special_allowance} onChange={s("special_allowance")} /></Field>
        <Field label="Other allowances" error={errors.other_allowances}><Input type="number" min={0} value={f.other_allowances} onChange={s("other_allowances")} /></Field>
        <Field label="Monthly TDS" error={errors.monthly_tds} hint="Leave blank to compute from the regime"><Input type="number" min={0} value={f.monthly_tds} onChange={s("monthly_tds")} /></Field>
        <Field label="Other deductions" error={errors.other_deductions}><Input type="number" min={0} value={f.other_deductions} onChange={s("other_deductions")} /></Field>
        <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.pf_enabled} onChange={(e) => setF((x) => ({ ...x, pf_enabled: e.target.checked }))} /> Provident fund</label>
        <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.esi_enabled} onChange={(e) => setF((x) => ({ ...x, esi_enabled: e.target.checked }))} /> ESI</label>
        <Field label="Note" error={errors.note} className="sm:col-span-2"><Input value={f.note} onChange={s("note")} placeholder="Annual revision, promotion…" /></Field>
      </div>
      <p className="mt-4 text-[14px] text-muted">Gross <span className="font-semibold text-foreground tabular">₹{gross.toLocaleString("en-IN")}</span> a month · ₹{(gross * 12).toLocaleString("en-IN")} a year</p>
      {errors.detail && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail}</p>}
    </Dialog>
  );
}

/** Write or edit a review. */
export function ReviewDialog({ open, onOpenChange, review, employeeId }: { open: boolean; onOpenChange: (o: boolean) => void; review?: Review | null; employeeId?: number }) {
  const qc = useQueryClient();
  const me = useMe();
  const people = useEmployees(open && !review && !employeeId);
  const y = new Date().getFullYear();
  const init = () => ({
    employee_id: String(review?.person.id ?? employeeId ?? ""), period: review?.period ?? `${y}`, period_start: review?.period_start ?? `${y}-01-01`,
    period_end: review?.period_end ?? isoDate(new Date()), rating: String(review?.rating ?? 3), strengths: review?.strengths ?? "",
    improvements: review?.improvements ?? "", goals: review?.goals ?? "",
  });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open ? review?.id ?? "new" : null, () => { setF(init()); setErrors({}); });
  const s = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, employee_id: Number(f.employee_id), rating: Number(f.rating) };
      return review ? api.patch(`/hr/reviews/${review.id}`, body) : api.post("/hr/reviews", body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success("Review saved as a draft"); qc.invalidateQueries({ queryKey: ["hr-reviews"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={review ? "Edit review" : "Write a review"} description="It stays a draft, visible only to you, until you share it." size="lg"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save draft</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {!review && !employeeId && (
          <Field label="Person" required error={errors.employee_id} className="sm:col-span-2">
            <Select value={f.employee_id} onChange={s("employee_id")}>
              <option value="">Choose…</option>
              {(people.data ?? []).filter((p) => p.person.id !== me.id).map((p) => <option key={p.person.id} value={p.person.id}>{p.person.name}{p.person.department && ` · ${p.person.department}`}</option>)}
            </Select>
          </Field>
        )}
        <Field label="Period" required error={errors.period}><Input value={f.period} onChange={s("period")} placeholder="2026 H1" /></Field>
        <Field label="Rating" required error={errors.rating}><Select value={f.rating} onChange={s("rating")}>{[5, 4, 3, 2, 1].map((r) => <option key={r} value={r}>{r} · {RATING[r]}</option>)}</Select></Field>
        <Field label="From" error={errors.period_start}><Input type="date" value={f.period_start} onChange={s("period_start")} /></Field>
        <Field label="To" error={errors.period_end}><Input type="date" value={f.period_end} onChange={s("period_end")} /></Field>
        <Field label="Strengths" error={errors.strengths} className="sm:col-span-2"><Textarea rows={3} value={f.strengths} onChange={s("strengths")} /></Field>
        <Field label="To improve" error={errors.improvements} className="sm:col-span-2"><Textarea rows={3} value={f.improvements} onChange={s("improvements")} /></Field>
        <Field label="Goals for next period" error={errors.goals} className="sm:col-span-2"><Textarea rows={3} value={f.goals} onChange={s("goals")} /></Field>
      </div>
      {errors.detail && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail}</p>}
    </Dialog>
  );
}

/** Resign, or (HR) start a separation for someone. */
export function SeparationDialog({ open, onOpenChange, employeeId }: { open: boolean; onOpenChange: (o: boolean) => void; employeeId?: number }) {
  const qc = useQueryClient();
  const me = useMe();
  const hr = hasPermission(me, "hr.create");
  const forOther = employeeId !== undefined && employeeId !== me.id;
  const pick = hr && employeeId === undefined;
  const people = useEmployees(open && pick);
  const init = () => ({ employee_id: String(employeeId ?? me.id), kind: "RESIGNATION", notice_date: isoDate(new Date()), last_working_day: "", reason: "" });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open, () => { if (open) { setF(init()); setErrors({}); } });
  const self = Number(f.employee_id) === me.id;
  const s = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = useMutation({
    mutationFn: () => api.post("/hr/separations", { ...f, employee_id: Number(f.employee_id), kind: self ? "RESIGNATION" : f.kind, last_working_day: f.last_working_day || null }),
    meta: { form: true },
    onSuccess: () => { toast.success(self ? "Resignation sent to HR" : "Separation started"); qc.invalidateQueries({ queryKey: ["hr-separations"] }); qc.invalidateQueries({ queryKey: ["hr-employee"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={self && !forOther ? "Resign" : "Start a separation"}
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>{self ? "Send resignation" : "Start"}</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        {pick && (
          <Field label="Person" className="sm:col-span-2" error={errors.employee_id}>
            <Select value={f.employee_id} onChange={s("employee_id")}>
              <option value={me.id}>Myself</option>
              {(people.data ?? []).filter((p) => p.person.id !== me.id).map((p) => <option key={p.person.id} value={p.person.id}>{p.person.name}</option>)}
            </Select>
          </Field>
        )}
        {!self && <Field label="Kind" error={errors.kind} className="sm:col-span-2"><Select value={f.kind} onChange={s("kind")}>{Object.entries(SEPARATION_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>}
        <Field label="Notice given on" error={errors.notice_date}><Input type="date" value={f.notice_date} onChange={s("notice_date")} /></Field>
        <Field label="Last working day" error={errors.last_working_day} hint="Blank: from the notice period"><Input type="date" value={f.last_working_day} onChange={s("last_working_day")} /></Field>
        <Field label="Reason" error={errors.reason} className="sm:col-span-2"><Textarea rows={3} value={f.reason} onChange={s("reason")} /></Field>
      </div>
      {errors.detail && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail}</p>}
    </Dialog>
  );
}

export function ShiftDialog({ open, onOpenChange, shift }: { open: boolean; onOpenChange: (o: boolean) => void; shift?: Shift | null }) {
  const qc = useQueryClient();
  const init = () => ({
    name: shift?.name ?? "", start_time: shift?.start_time?.slice(0, 5) ?? "09:30", end_time: shift?.end_time?.slice(0, 5) ?? "18:30",
    grace_minutes: String(shift?.grace_minutes ?? 15), weekly_offs: shift?.weekly_offs ?? [6], is_default: shift?.is_default ?? false, is_active: shift?.is_active ?? true,
  });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open ? shift?.id ?? "new" : null, () => { setF(init()); setErrors({}); });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, grace_minutes: Number(f.grace_minutes) || 0 };
      return shift ? api.patch(`/hr/shifts/${shift.id}`, body) : api.post("/hr/shifts", body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success("Shift saved"); qc.invalidateQueries({ queryKey: ["hr-shifts"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const toggle = (d: number) => setF((x) => ({ ...x, weekly_offs: x.weekly_offs.includes(d) ? x.weekly_offs.filter((v) => v !== d) : [...x.weekly_offs, d].sort() }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={shift ? "Edit shift" : "New shift"} size="sm"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name" required error={errors.name} className="sm:col-span-2"><Input value={f.name} onChange={(e) => setF((x) => ({ ...x, name: e.target.value }))} /></Field>
        <Field label="Starts" error={errors.start_time}><Input type="time" value={f.start_time} onChange={(e) => setF((x) => ({ ...x, start_time: e.target.value }))} /></Field>
        <Field label="Ends" error={errors.end_time}><Input type="time" value={f.end_time} onChange={(e) => setF((x) => ({ ...x, end_time: e.target.value }))} /></Field>
        <Field label="Grace (minutes)" error={errors.grace_minutes} className="sm:col-span-2"><Input type="number" min={0} value={f.grace_minutes} onChange={(e) => setF((x) => ({ ...x, grace_minutes: e.target.value }))} /></Field>
        <Field label="Weekly offs" error={errors.weekly_offs} className="sm:col-span-2">
          <div className="flex flex-wrap gap-1">
            {WEEKDAYS.map((d, i) => (
              <button key={d} type="button" onClick={() => toggle(i)} aria-pressed={f.weekly_offs.includes(i)}
                className={cn("h-7 rounded-md px-2 text-[13px] transition-colors", f.weekly_offs.includes(i) ? "bg-active font-medium" : "text-muted hover:bg-hover")}>{d}</button>
            ))}
          </div>
        </Field>
        <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.is_default} onChange={(e) => setF((x) => ({ ...x, is_default: e.target.checked }))} /> Default shift</label>
        <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.is_active} onChange={(e) => setF((x) => ({ ...x, is_active: e.target.checked }))} /> In use</label>
      </div>
      {errors.detail && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail}</p>}
    </Dialog>
  );
}

/** Payroll section tabs: runs for payroll staff, own payslips for everyone. */
export function PayrollTabs() {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();
  const items = [...(me.capabilities.view_payroll ? [["/payroll", "Runs"]] : []), ["/payroll/payslips", me.capabilities.view_payroll ? "Payslips" : "My payslips"]];
  const active = [...items].reverse().find(([href]) => pathname === href || pathname.startsWith(href + "/"))?.[0] ?? items[0][0];
  return <Tabs value={active} onValueChange={(v) => router.push(v)} items={items.map(([value, label]) => ({ value, label }))} />;
}
