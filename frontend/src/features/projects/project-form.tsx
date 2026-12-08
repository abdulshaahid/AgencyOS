"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { useDepartments, usePeoplePicker, useOnChange } from "@/lib/hooks";
import { PRIORITY, PROJECT_COLORS, PROJECT_STATUS } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { Client, Paginated, Priority, Project, ProjectStatus } from "@/lib/types";
import { BILLING_TYPE, type BillingType } from "@/lib/it";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/input";

export function ProjectFormDialog({ open, onOpenChange, project }: { open: boolean; onOpenChange: (o: boolean) => void; project?: Project }) {
  const me = useMe();
  const router = useRouter();
  const qc = useQueryClient();
  const clients = useQuery({ queryKey: ["clients", "picker"], queryFn: () => api.get<Paginated<Client>>("/clients", { page_size: 200 }), enabled: open });
  const managers = usePeoplePicker("projects.edit");
  const people = usePeoplePicker("projects.view");
  const depts = useDepartments();
  const blank = {
    name: "", key: "", description: "", client_id: "", department_id: "", manager_id: String(me.id), status: "PLANNING" as ProjectStatus,
    priority: "MEDIUM" as Priority, start_date: "", due_date: "", budget_hours: "", billable: true, color: PROJECT_COLORS[0], member_ids: [] as number[],
    billing_type: "FIXED" as BillingType, contract_value: "", hourly_rate: "", qa_required: false,
  };
  const it = !!me.features?.["it-projects"];
  const moneyEdit = me.fields_access["projects.revenue"] === "edit";
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});

  useOnChange(open ? `p:${project?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(project ? {
      name: project.name, key: project.key, description: project.description, client_id: String(project.client.id),
      department_id: project.department ? String(project.department.id) : "", manager_id: String(project.manager.id),
      status: project.status, priority: project.priority, start_date: project.start_date ?? "", due_date: project.due_date ?? "",
      budget_hours: project.budget_hours, billable: project.billable, color: project.color, member_ids: project.members.map((m) => m.id),
      billing_type: project.billing_type ?? "FIXED", contract_value: project.contract_value ?? "", hourly_rate: project.hourly_rate ?? "",
      qa_required: !!project.qa_required,
    } : blank);
  });

  const save = useMutation({
    mutationFn: () => {
      const { contract_value, hourly_rate, ...rest } = f;
      const body = {
        ...rest, ...(moneyEdit ? { contract_value: contract_value || 0, hourly_rate: hourly_rate || null } : {}),
        client_id: Number(f.client_id) || null, department_id: f.department_id ? Number(f.department_id) : null,
        manager_id: Number(f.manager_id), start_date: f.start_date || null, due_date: f.due_date || null, budget_hours: f.budget_hours || 0,
      };
      return project ? api.patch<Project>(`/projects/${project.id}`, body) : api.post<Project>("/projects", body);
    },
    meta: { form: true },
    onSuccess: (p) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      qc.invalidateQueries({ queryKey: ["project"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast.success(project ? "Project updated" : "Project created");
      onOpenChange(false);
      if (!project) router.push(`/projects/${p.id}`);
    },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const toggleMember = (id: number) => setF((s) => ({ ...s, member_ids: s.member_ids.includes(id) ? s.member_ids.filter((x) => x !== id) : [...s.member_ids, id] }));

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={project ? "Project settings" : "New project"}
      size="lg"
      footer={<>
        <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button variant="primary" type="submit" form="project-form" loading={save.isPending}>{project ? "Save changes" : "Create project"}</Button>
      </>}
    >
      <form id="project-form" className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="grid gap-3 sm:grid-cols-[1fr_120px]">
          <Field label="Project name" required error={errors.name}>
            <Input value={f.name} onChange={(e) => {
              const name = e.target.value;
              setF((s) => ({ ...s, name, key: project || s.key && s.key !== autoKey(s.name) ? s.key : autoKey(name) }));
            }} autoFocus placeholder="e.g. Website redesign" />
          </Field>
          <Field label="Key" required error={errors.key} hint="Task prefix">
            <Input value={f.key} onChange={(e) => setF((s) => ({ ...s, key: e.target.value.toUpperCase().slice(0, 6) }))} placeholder="WEB" className="font-mono uppercase" />
          </Field>
        </div>
        <Field label="Description" error={errors.description}>
          <Textarea value={f.description} onChange={set("description")} rows={2} placeholder="Goals, scope, links…" />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Client" required error={errors.client_id}>
            <Select value={f.client_id} onChange={set("client_id")}>
              <option value="">Select a client…</option>
              {clients.data?.results.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="Project manager" error={errors.manager_id} hint={!hasPermission(me, "projects.assign") ? "You manage the projects you create" : undefined}>
            <Select value={f.manager_id} onChange={set("manager_id")} disabled={!hasPermission(me, "projects.assign")}>
              {managers.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
            </Select>
          </Field>
          <Field label="Status"><Select value={f.status} onChange={set("status")}>{(Object.keys(PROJECT_STATUS) as ProjectStatus[]).map((s) => <option key={s} value={s}>{PROJECT_STATUS[s].label}</option>)}</Select></Field>
          <Field label="Priority"><Select value={f.priority} onChange={set("priority")}>{(Object.keys(PRIORITY) as Priority[]).map((p) => <option key={p} value={p}>{PRIORITY[p].label}</option>)}</Select></Field>
          <Field label="Start date" error={errors.start_date}><Input type="date" value={f.start_date} onChange={set("start_date")} /></Field>
          <Field label="Due date" error={errors.due_date}><Input type="date" value={f.due_date} onChange={set("due_date")} /></Field>
          <Field label="Budget (hours)" error={errors.budget_hours}><Input inputMode="decimal" value={f.budget_hours} onChange={set("budget_hours")} placeholder="0" /></Field>
          <Field label="Department"><Select value={f.department_id} onChange={set("department_id")}><option value="">None</option>{depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        </div>
        <div className="flex flex-wrap items-center gap-6">
          <div className="flex flex-col gap-1.5">
            <span className="text-[12px] font-medium text-muted">Colour</span>
            <div className="flex gap-1.5">
              {PROJECT_COLORS.map((c) => (
                <button key={c} type="button" onClick={() => setF((s) => ({ ...s, color: c }))} aria-label={`Colour ${c}`}
                  className={cn("flex size-6 items-center justify-center rounded-md transition-transform duration-100 hover:scale-110", f.color === c && "ring-2 ring-offset-2 ring-offset-surface")}
                  style={{ background: c, ["--tw-ring-color" as string]: c }}>
                  {f.color === c && <CheckIcon className="size-3.5 text-white" />}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.billable} onChange={(e) => setF((s) => ({ ...s, billable: e.target.checked }))} /> Billable by default</label>
          {it && <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.qa_required} onChange={(e) => setF((s) => ({ ...s, qa_required: e.target.checked }))} /> Tasks need a QA pass before Done</label>}
        </div>
        {it && (
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Billing"><Select value={f.billing_type} onChange={set("billing_type")}>{(Object.keys(BILLING_TYPE) as BillingType[]).map((b) => <option key={b} value={b}>{BILLING_TYPE[b]}</option>)}</Select></Field>
            {moneyEdit && <Field label="Contract value (₹, excl. GST)" error={errors.contract_value}><Input inputMode="decimal" value={f.contract_value} onChange={set("contract_value")} placeholder="0" /></Field>}
            {moneyEdit && f.billing_type === "TM" && <Field label="Hourly rate (₹)" error={errors.hourly_rate}><Input inputMode="decimal" value={f.hourly_rate} onChange={set("hourly_rate")} /></Field>}
          </div>
        )}
        <Field label={`Team members (${f.member_ids.length})`} error={errors.member_ids}>
          <div className="grid max-h-48 grid-cols-1 gap-0.5 overflow-y-auto rounded-md p-1 shadow-[inset_0_0_0_1px_var(--border)] scrollbar-thin sm:grid-cols-2">
            {people.data?.filter((u) => String(u.id) !== f.manager_id).map((u) => (
              <label key={u.id} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-[14px] hover-fill">
                <Checkbox checked={f.member_ids.includes(u.id)} onChange={() => toggleMember(u.id)} />
                <Avatar user={u} size="xs" />
                <span className="truncate">{u.full_name}</span>
                <span className="ml-auto truncate text-[12px] text-subtle">{u.job_title}</span>
              </label>
            ))}
          </div>
        </Field>
      </form>
    </Dialog>
  );
}

function autoKey(name: string) {
  const words = name.toUpperCase().replace(/[^A-Z0-9 ]/g, "").split(/\s+/).filter(Boolean);
  if (!words.length) return "";
  return (words.length === 1 ? words[0].slice(0, 3) : words.map((w) => w[0]).join("")).slice(0, 5);
}
