"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError, errorMessage } from "@/lib/api";
import type { Batch, Course } from "@/lib/crm";
import type { UserMini, Paginated } from "@/lib/types";
import { useOnChange } from "@/lib/hooks";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";

const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const MODE: Record<string, string> = { CLASSROOM: "Classroom", ONLINE: "Online", HYBRID: "Hybrid" };
type Errors = Record<string, string>;
const errorsOf = (e: unknown): Errors =>
  e instanceof ApiError && e.body && typeof e.body === "object" && !Array.isArray(e.body)
    ? Object.fromEntries(Object.entries(e.body as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v) ? v.join(" ") : String(v)]))
    : { detail: errorMessage(e) };

export function CourseDialog({ academyId, course, open, onOpenChange }: { academyId: number; course?: Course; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const blank = { name: "", code: "", fee: "", duration_weeks: "12", duration_hours: "", mode: "CLASSROOM", pass_percentage: "40", description: "", is_active: "1" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open ? `c-${course?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(course ? { name: course.name, code: course.code, fee: course.fee, duration_weeks: String(course.duration_weeks), duration_hours: String(course.duration_hours || ""), mode: course.mode, pass_percentage: String(course.pass_percentage), description: course.description, is_active: course.is_active ? "1" : "0" } : blank);
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, academy_id: academyId, duration_weeks: Number(f.duration_weeks) || 0, duration_hours: Number(f.duration_hours) || 0, pass_percentage: Number(f.pass_percentage) || 0, is_active: f.is_active === "1" };
      return course ? api.patch(`/academy/courses/${course.id}`, { ...body, version: course.version }) : api.post("/academy/courses", body);
    },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["courses"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={course ? course.name : "New course"}
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="course-form" loading={save.isPending}>Save</Button></>}>
      <form id="course-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Name" required error={errors.name} className="sm:col-span-2"><Input autoFocus value={f.name} onChange={set("name")} /></Field>
        <Field label="Code" required error={errors.code}><Input value={f.code} onChange={set("code")} placeholder="DM-PRO" /></Field>
        <Field label="Fee (₹)" required error={errors.fee}><Input type="number" min="0" value={f.fee} onChange={set("fee")} /></Field>
        <Field label="Weeks" error={errors.duration_weeks}><Input type="number" min="1" value={f.duration_weeks} onChange={set("duration_weeks")} /></Field>
        <Field label="Hours" error={errors.duration_hours}><Input type="number" min="0" value={f.duration_hours} onChange={set("duration_hours")} /></Field>
        <Field label="Mode"><Select value={f.mode} onChange={set("mode")}>{Object.entries(MODE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <Field label="Pass mark (%)" error={errors.pass_percentage}><Input type="number" min="0" max="100" value={f.pass_percentage} onChange={set("pass_percentage")} /></Field>
        {course && <Field label="Status"><Select value={f.is_active} onChange={set("is_active")}><option value="1">Open for admission</option><option value="0">Closed</option></Select></Field>}
        <Field label="Description" className="sm:col-span-2"><Textarea rows={3} value={f.description} onChange={set("description")} /></Field>
        {(errors.detail || errors.non_field_errors) && <Callout tone="red" className="sm:col-span-2">{errors.detail || errors.non_field_errors}</Callout>}
      </form>
    </Dialog>
  );
}

export function BatchDialog({ academyId, batch, open, onOpenChange }: { academyId: number; batch?: Batch; open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const courses = useQuery({ queryKey: ["courses", String(academyId), "active"], queryFn: () => api.get<Paginated<Course>>("/academy/courses", { academy: academyId, active: 1, page_size: 200 }), enabled: open });
  const trainers = useQuery({ queryKey: ["academy-trainers", academyId], queryFn: () => api.get<{ id: number; user: UserMini; is_active: boolean }[]>(`/academy/academies/${academyId}/trainers`), enabled: open });
  const blank = { course_id: "", name: "", trainer_id: "", start_date: "", end_date: "", days: ["mon", "wed", "fri"], start_time: "10:00", end_time: "12:00", capacity: "25", mode: "CLASSROOM", location: "", status: "PLANNED" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open ? `b-${batch?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(batch ? { course_id: String(batch.course_id), name: batch.name, trainer_id: String(batch.trainer?.id ?? ""), start_date: batch.start_date, end_date: batch.end_date ?? "", days: batch.days,
      start_time: batch.start_time?.slice(0, 5) ?? "", end_time: batch.end_time?.slice(0, 5) ?? "", capacity: String(batch.capacity), mode: batch.mode, location: batch.location, status: batch.status } : blank);
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, course_id: Number(f.course_id), trainer_id: f.trainer_id ? Number(f.trainer_id) : null, end_date: f.end_date || null, start_time: f.start_time || null, end_time: f.end_time || null, capacity: Number(f.capacity) || 1 };
      return batch ? api.patch(`/academy/batches/${batch.id}`, { ...body, version: batch.version }) : api.post("/academy/batches", body);
    },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["batches"] }); qc.invalidateQueries({ queryKey: ["batch"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const set = (k: keyof Omit<typeof f, "days">) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const toggleDay = (d: string) => setF((s) => ({ ...s, days: s.days.includes(d) ? s.days.filter((x) => x !== d) : DAYS.filter((x) => x === d || s.days.includes(x)) }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={batch ? batch.code : "New batch"} size="lg"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="batch-form" loading={save.isPending}>Save</Button></>}>
      <form id="batch-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Course" required error={errors.course_id}><Select disabled={!!batch} value={f.course_id} onChange={set("course_id")}><option value="">Choose…</option>{(courses.data?.results ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</Select></Field>
        <Field label="Name" hint="Optional, e.g. Weekend June" error={errors.name}><Input value={f.name} onChange={set("name")} /></Field>
        <Field label="Trainer" error={errors.trainer_id}><Select value={f.trainer_id} onChange={set("trainer_id")}><option value="">Not assigned</option>{(trainers.data ?? []).filter((t) => t.is_active).map((t) => <option key={t.user.id} value={t.user.id}>{t.user.full_name}</option>)}</Select></Field>
        <Field label="Capacity" error={errors.capacity}><Input type="number" min="1" value={f.capacity} onChange={set("capacity")} /></Field>
        <Field label="Starts" required error={errors.start_date}><Input type="date" value={f.start_date} onChange={set("start_date")} /></Field>
        <Field label="Ends" error={errors.end_date}><Input type="date" value={f.end_date} onChange={set("end_date")} /></Field>
        <div className="sm:col-span-2">
          <p className="mb-1 text-[12px] text-muted">Class days</p>
          <div className="flex flex-wrap gap-1.5">
            {DAYS.map((d) => <button key={d} type="button" aria-pressed={f.days.includes(d)} onClick={() => toggleDay(d)} className="w-11 rounded-md py-0.5 text-[13px] capitalize shadow-[inset_0_0_0_1px_var(--border)] aria-pressed:bg-[var(--c-blue-bg)] aria-pressed:text-[var(--c-blue)] aria-pressed:shadow-none">{d}</button>)}
          </div>
        </div>
        <Field label="From"><Input type="time" value={f.start_time} onChange={set("start_time")} /></Field>
        <Field label="To" error={errors.end_time}><Input type="time" value={f.end_time} onChange={set("end_time")} /></Field>
        <Field label="Mode"><Select value={f.mode} onChange={set("mode")}>{Object.entries(MODE).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <Field label="Location / link"><Input value={f.location} onChange={set("location")} /></Field>
        {batch && <Field label="Status" error={errors.status}><Select value={f.status} onChange={set("status")}><option value="PLANNED">Planned</option><option value="ONGOING">Ongoing</option><option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option></Select></Field>}
        {(errors.detail || errors.non_field_errors) && <Callout tone="red" className="sm:col-span-2">{errors.detail || errors.non_field_errors}</Callout>}
      </form>
    </Dialog>
  );
}
