"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { fmtMinutes, isoDate, parseDuration } from "@/lib/format";
import { useMyProjects, useOnChange } from "@/lib/hooks";
import { useMe } from "@/lib/session";
import type { Paginated, Task, TimeEntry } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select } from "@/components/ui/input";

export function TimeEntryDialog({
  open, onOpenChange, entry, defaultDate,
}: { open: boolean; onOpenChange: (o: boolean) => void; entry?: TimeEntry | null; defaultDate?: string }) {
  const me = useMe();
  const qc = useQueryClient();
  const projects = useMyProjects(open);
  const [f, setF] = useState({ project_id: "", task_id: "", date: isoDate(new Date()), duration: "", description: "", billable: true });
  const [errors, setErrors] = useState<Record<string, string>>({});

  useOnChange(open ? `e:${entry?.id ?? "new"}:${defaultDate ?? ""}` : null, () => {
    setErrors({});
    setF(entry ? {
      project_id: String(entry.project.id), task_id: entry.task ? String(entry.task.id) : "", date: entry.date,
      duration: fmtMinutes(entry.minutes), description: entry.description, billable: entry.billable,
    } : { project_id: "", task_id: "", date: defaultDate ?? isoDate(new Date()), duration: "", description: "", billable: true });
  });

  const tasks = useQuery({
    queryKey: ["tasks", "for-time", f.project_id],
    queryFn: () => api.get<Paginated<Task>>("/tasks", { project: f.project_id, page_size: 300 }),
    enabled: open && !!f.project_id,
    select: (d) => [...d.results].sort((a, b) => Number(b.assignee?.id === me.id) - Number(a.assignee?.id === me.id)),
  });

  const save = useMutation({
    mutationFn: () => {
      const minutes = parseDuration(f.duration);
      if (!minutes) throw new ApiError(400, { detail: "Invalid duration", errors: { minutes: ["Use 1h 30m, 1:30 or 1.5"] } });
      const body = { project_id: Number(f.project_id), task_id: f.task_id ? Number(f.task_id) : null, date: f.date, minutes, description: f.description, billable: f.billable };
      return entry ? api.patch(`/time-entries/${entry.id}`, body) : api.post("/time-entries", body);
    },
    meta: { form: true },
    onSuccess: () => {
      toast.success(entry ? "Entry updated" : "Time logged");
      qc.invalidateQueries({ queryKey: ["timesheet"] });
      qc.invalidateQueries({ queryKey: ["tasks"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      onOpenChange(false);
    },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });

  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const parsed = parseDuration(f.duration);
  const selectedProject = projects.data?.find((p) => String(p.id) === f.project_id);

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={entry ? "Edit time entry" : "Log time"}
      footer={<>
        <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button>
        <Button variant="primary" type="submit" form="time-form" loading={save.isPending}>{entry ? "Save" : "Log time"}</Button>
      </>}>
      <form id="time-form" className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Project" required error={errors.project_id}>
          <Select value={f.project_id} onChange={(e) => {
            const p = projects.data?.find((x) => String(x.id) === e.target.value);
            setF((s) => ({ ...s, project_id: e.target.value, task_id: "", billable: p?.billable ?? true }));
          }}>
            <option value="">Select a project…</option>
            {projects.data?.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.client.name}</option>)}
          </Select>
        </Field>
        <Field label="Task" error={errors.task_id} hint="Your assigned tasks are listed first">
          <Select value={f.task_id} onChange={set("task_id")} disabled={!f.project_id}>
            <option value="">General project work</option>
            {tasks.data?.map((t) => <option key={t.id} value={t.id}>{t.code} · {t.title}{t.assignee?.id === me.id ? " (yours)" : ""}</option>)}
          </Select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Date" required error={errors.date}>
            <Input type="date" value={f.date} max={isoDate(new Date())} onChange={set("date")} />
          </Field>
          <Field label="Duration" required error={errors.minutes} hint={parsed ? `= ${fmtMinutes(parsed)}` : "e.g. 1h 30m, 1:30, 1.5"}>
            <Input value={f.duration} onChange={set("duration")} placeholder="1h 30m" autoFocus={!!entry} />
          </Field>
        </div>
        <Field label="What did you work on?" required error={errors.description}>
          <Input value={f.description} onChange={set("description")} placeholder="Implemented checkout validation" />
        </Field>
        <label className="flex items-center gap-2 text-[14px]">
          <Checkbox checked={f.billable} onChange={(e) => setF((s) => ({ ...s, billable: e.target.checked }))} />
          Billable{selectedProject && !selectedProject.billable && <span className="text-[12px] text-muted">(project is non-billable by default)</span>}
        </label>
      </form>
    </Dialog>
  );
}
