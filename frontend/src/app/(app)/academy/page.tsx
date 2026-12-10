"use client";

import { Suspense, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { format, startOfMonth } from "date-fns";
import { GraduationCapIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { BATCH_STATUS, ENROLMENT_STATUS, useAcademies, type Batch, type Course, type StudentRow } from "@/lib/crm";
import { fmtShortDate, formatINR } from "@/lib/format";
import { useDebounced, useOnChange } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout, Progress, StatCard } from "@/components/ui/card";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Segmented, Skeleton, Tabs, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { AdmitDialog } from "@/features/academy/dialogs";
import { BatchDialog, CourseDialog } from "@/features/academy/catalogue";

export default function AcademyPage() {
  return (
    <RequireCapability cap="view_academy">
      <Suspense fallback={<Skeleton className="h-96" />}><Academy /></Suspense>
    </RequireCapability>
  );
}

const STUDENT_STATUS: Record<string, string> = { ACTIVE: "Active", COMPLETED: "Completed", ALUMNI: "Alumni", DROPPED: "Dropped out" };

function Academy() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const academies = useAcademies();
  const list = academies.data ?? [];
  const aid = Number(params.get("a")) || list.find((a) => a.business_unit.id === me.business_unit?.id)?.id || list[0]?.id;
  const academy = list.find((a) => a.id === aid);
  const tab = params.get("tab") ?? "students";
  const nav = (patch: Record<string, string>) => {
    const q = new URLSearchParams(params.toString());
    for (const [k, v] of Object.entries(patch)) q.set(k, v);
    router.replace(`${pathname}?${q}`, { scroll: false });
  };
  const [admitting, setAdmitting] = useState(false);

  if (academies.isError) return <EmptyState icon={<GraduationCapIcon />} title="Academy unavailable" description={errorMessage(academies.error)} />;
  if (!academies.data) return <Skeleton className="h-96" />;
  if (!academy) return <EmptyState icon={<GraduationCapIcon />} title="No academies" description="You aren't part of an academy unit." />;

  return (
    <div>
      <PageHeader icon={<GraduationCapIcon />} title={academy.name} description={`${academy.counts.courses} courses · ${academy.counts.batches} batches · ${academy.counts.students} students`}
        actions={hasPermission(me, "academy.create") && <Button variant="primary" size="sm" onClick={() => setAdmitting(true)}><PlusIcon /> Admit student</Button>}>
        {list.length > 1 && <Segmented value={String(aid)} onChange={(v) => nav({ a: v })} options={list.map((a) => ({ value: String(a.id), label: a.code }))} />}
        <Tabs value={tab} onValueChange={(v) => nav({ tab: v })} items={[
          { value: "students", label: "Students" }, { value: "batches", label: "Batches" }, { value: "courses", label: "Courses" },
          ...(hasPermission(me, "academy.view", "business_unit") ? [{ value: "report", label: "Report" }] : []),
        ]} />
      </PageHeader>
      <div key={`${aid}-${tab}`} className="animate-fade">
        {tab === "students" && <Students academyId={aid!} />}
        {tab === "batches" && <Batches academyId={aid!} />}
        {tab === "courses" && <Courses academyId={aid!} />}
        {tab === "report" && <Report academyId={aid!} />}
      </div>
      <AdmitDialog open={admitting} onOpenChange={setAdmitting} academyId={aid} />
    </div>
  );
}

const PAGE = 50;

function Students({ academyId }: { academyId: number }) {
  const router = useRouter();
  const me = useMe();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("ACTIVE");
  const [fees, setFees] = useState("");
  const [page, setPage] = useState(1);
  const search = useDebounced(q);
  useOnChange(`${search}|${status}|${fees}`, () => setPage(1));
  const seeFees = !!me.fields_access["academy.fees"];
  const list = useQuery({
    queryKey: ["students", academyId, search, status, fees, page],
    queryFn: () => api.get<Paginated<StudentRow>>("/academy/students", { academy: academyId, q: search || undefined, status: status || undefined, fees: fees || undefined, page, page_size: PAGE }),
    placeholderData: (p) => p,
  });
  const rows = list.data?.results ?? [];
  const count = list.data?.count ?? 0;
  return (
    <div>
      <ViewBar className="mb-3">
        <SearchInput value={q} onChange={setQ} placeholder="Name, code or phone" />
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="">Any status</option>{Object.entries(STUDENT_STATUS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</FilterSelect>
        {seeFees && <FilterSelect label="Fees" value={fees} onChange={setFees}><option value="">Any</option><option value="due">Balance due</option><option value="overdue">Overdue</option></FilterSelect>}
      </ViewBar>
      {!list.data ? <Skeleton className="h-80" /> : !rows.length ? <EmptyState icon={<GraduationCapIcon />} title="No students match" /> : (
        <>
          <Table hide={{ sm: [3, 4, 5] }}>
            <thead><tr><Th>Student</Th><Th>Phone</Th><Th>Courses</Th><Th>Counsellor</Th><Th>Joined</Th></tr></thead>
            <tbody>
              {rows.map((s) => (
                <Tr key={s.id} onClick={() => router.push(`/academy/students/${s.id}`)}>
                  <Td><span className="font-medium">{s.name}</span><span className="ml-1.5 font-mono text-[12px] text-muted">{s.code}</span></Td>
                  <Td className="tabular">{s.phone}</Td>
                  <Td><span className="flex flex-wrap gap-1">{s.courses.map((c) => <Badge key={c.enrolment_id} tone={ENROLMENT_STATUS[c.status]?.tone ?? "neutral"}>{c.name}</Badge>)}</span></Td>
                  <Td>{s.owner && <span className="flex items-center gap-1.5 text-muted"><Avatar user={s.owner} size="xs" />{s.owner.full_name}</span>}</Td>
                  <Td className="text-muted">{fmtShortDate(s.registered_on)}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          {count > PAGE && (
            <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
              <span className="tabular">{(page - 1) * PAGE + 1}–{Math.min(page * PAGE, count)} of {count}</span>
              <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
              <Button size="sm" variant="ghost" disabled={page * PAGE >= count} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function Batches({ academyId }: { academyId: number }) {
  const me = useMe();
  const router = useRouter();
  const [status, setStatus] = useState("PLANNED,ONGOING");
  const [creating, setCreating] = useState(false);
  const list = useQuery({ queryKey: ["batches", academyId, status], queryFn: () => api.get<Paginated<Batch>>("/academy/batches", { academy: academyId, status: status || undefined, page_size: 100 }) });
  const rows = list.data?.results ?? [];
  return (
    <div>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="PLANNED,ONGOING">Planned & ongoing</option><option value="COMPLETED">Completed</option><option value="CANCELLED">Cancelled</option><option value="">All</option></FilterSelect>
        {hasPermission(me, "academy.edit", "business_unit") && <Button size="sm" variant="primary" className="ml-auto" onClick={() => setCreating(true)}><PlusIcon /> New batch</Button>}
      </ViewBar>
      {!list.data ? <Skeleton className="h-64" /> : !rows.length ? <EmptyState icon={<GraduationCapIcon />} title="No batches" /> : (
        <Table hide={{ sm: [3, 4] }}>
          <thead><tr><Th>Batch</Th><Th>Status</Th><Th>Trainer</Th><Th>Schedule</Th><Th>Seats</Th></tr></thead>
          <tbody>
            {rows.map((b) => (
              <Tr key={b.id} onClick={() => router.push(`/academy/batches/${b.id}`)}>
                <Td><span className="font-medium">{b.course.name}</span><span className="block text-[12px] text-muted"><span className="font-mono">{b.code}</span>{b.name && ` · ${b.name}`}</span></Td>
                <Td><Badge tone={BATCH_STATUS[b.status].tone}>{BATCH_STATUS[b.status].label}</Badge></Td>
                <Td className="text-muted">{b.trainer?.full_name ?? "—"}</Td>
                <Td className="text-muted">{fmtShortDate(b.start_date)}{b.end_date && ` – ${fmtShortDate(b.end_date)}`}<span className="block text-[12px] capitalize">{b.days.join(", ")}{b.start_time && ` · ${b.start_time.slice(0, 5)}`}</span></Td>
                <Td className="w-36"><span className="flex items-center gap-2"><Progress value={(b.enrolled / b.capacity) * 100} tone={b.enrolled >= b.capacity ? "warn" : "primary"} className="flex-1" /><span className="text-[13px] tabular">{b.enrolled}/{b.capacity}</span></span></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <BatchDialog academyId={academyId} open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function Courses({ academyId }: { academyId: number }) {
  const me = useMe();
  const [editing, setEditing] = useState<Course | "new" | null>(null);
  const list = useQuery({ queryKey: ["courses", String(academyId), "all"], queryFn: () => api.get<Paginated<Course>>("/academy/courses", { academy: academyId, page_size: 200 }) });
  const canEdit = hasPermission(me, "academy.edit", "business_unit");
  const seeFees = !!me.fields_access["academy.fees"];
  const rows = list.data?.results ?? [];
  return (
    <div>
      {canEdit && <div className="mb-3 flex justify-end"><Button size="sm" variant="primary" onClick={() => setEditing("new")}><PlusIcon /> New course</Button></div>}
      {!list.data ? <Skeleton className="h-64" /> : !rows.length ? <EmptyState icon={<GraduationCapIcon />} title="No courses yet" /> : (
        <Table hide={{ sm: [2, 4] }}>
          <thead><tr><Th>Course</Th><Th>Duration</Th>{seeFees && <Th align="right">Fee</Th>}<Th align="right">Batches</Th><Th align="right">Students</Th></tr></thead>
          <tbody>
            {rows.map((c) => (
              <Tr key={c.id} onClick={canEdit ? () => setEditing(c) : undefined}>
                <Td><span className="font-medium">{c.name}</span>{!c.is_active && <Badge tone="slate" className="ml-1.5">Closed</Badge>}<span className="block font-mono text-[12px] text-muted">{c.code}</span></Td>
                <Td className="text-muted">{c.duration_weeks} weeks{c.duration_hours ? ` · ${c.duration_hours} h` : ""}</Td>
                {seeFees && <Td align="right" className="tabular">{formatINR(c.fee, { decimals: 0 })}</Td>}
                <Td align="right" className="tabular">{c.active_batches}</Td>
                <Td align="right" className="tabular">{c.active_students}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <CourseDialog academyId={academyId} course={editing === "new" ? undefined : editing ?? undefined} open={!!editing} onOpenChange={(o) => !o && setEditing(null)} />
    </div>
  );
}

interface AcademyReport {
  period: { start: string; end: string };
  revenue?: { collected: string; refunded: string; net: string; outstanding: string };
  expenses?: { total: string; by_category: { category: string; amount: string }[] };
  result?: string;
  monthly?: { month: string; revenue: string; expenses: string }[];
  students: { enquiries_converted: number; new_enrolments: number; admissions: number; active: number; completed: number; dropped: number; by_course: { course__name: string; n: number; admitted: number }[] };
  performance: { average_score: string | null; pass_rate: number | null; completion_rate: number | null; attendance_rate: number | null; certificates: number; placed: number };
}

function Report({ academyId }: { academyId: number }) {
  const [start, setStart] = useState(() => format(startOfMonth(new Date()), "yyyy-MM-dd"));
  const [end, setEnd] = useState(() => format(new Date(), "yyyy-MM-dd"));
  const r = useQuery({ queryKey: ["academy-report", academyId, start, end], queryFn: () => api.get<AcademyReport>(`/academy/academies/${academyId}/report`, { start, end }) });
  if (r.isError) return <Callout tone="orange">{errorMessage(r.error)}</Callout>;
  const d = r.data;
  const pct = (v: number | null) => (v === null ? "—" : `${v}%`);
  return (
    <div className="flex flex-col gap-6">
      <ViewBar>
        <label className="flex items-center gap-2 text-[13px] text-muted">From <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className="h-7 rounded-md bg-transparent px-1.5 shadow-[inset_0_0_0_1px_var(--border)]" /></label>
        <label className="flex items-center gap-2 text-[13px] text-muted">To <input type="date" value={end} onChange={(e) => setEnd(e.target.value)} className="h-7 rounded-md bg-transparent px-1.5 shadow-[inset_0_0_0_1px_var(--border)]" /></label>
      </ViewBar>
      {!d ? <Skeleton className="h-80" /> : (
        <>
          <section>
            <h2 className="mb-2 text-[16px] font-semibold">Students</h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              <StatCard label="New enrolments" value={d.students.new_enrolments} />
              <StatCard label="Admissions" value={d.students.admissions} hint={`${d.students.enquiries_converted} from leads`} />
              <StatCard label="Active" value={d.students.active} />
              <StatCard label="Completed" value={d.students.completed} tone="good" />
              <StatCard label="Dropped" value={d.students.dropped} tone={d.students.dropped ? "warn" : "default"} />
              <StatCard label="Placed" value={d.performance.placed} />
            </div>
          </section>
          <section>
            <h2 className="mb-2 text-[16px] font-semibold">Performance</h2>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <StatCard label="Attendance" value={pct(d.performance.attendance_rate)} />
              <StatCard label="Pass rate" value={pct(d.performance.pass_rate)} />
              <StatCard label="Completion" value={pct(d.performance.completion_rate)} />
              <StatCard label="Average score" value={d.performance.average_score ? Number(d.performance.average_score).toFixed(1) : "—"} />
              <StatCard label="Certificates" value={d.performance.certificates} />
            </div>
          </section>
          {d.revenue && (
            <section>
              <h2 className="mb-2 text-[16px] font-semibold">Money</h2>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <StatCard label="Collected" value={formatINR(d.revenue.collected, { decimals: 0 })} />
                <StatCard label="Refunded" value={formatINR(d.revenue.refunded, { decimals: 0 })} />
                <StatCard label="Expenses" value={formatINR(d.expenses!.total, { decimals: 0 })} />
                <StatCard label="Result" value={formatINR(d.result!, { decimals: 0 })} tone={Number(d.result) < 0 ? "danger" : "good"} />
                <StatCard label="Outstanding fees" value={formatINR(d.revenue.outstanding, { decimals: 0 })} tone="warn" hint="All students, today" />
              </div>
              {d.expenses!.by_category.length > 0 && (
                <Table className="mt-4">
                  <thead><tr><Th>Expense category</Th><Th align="right">Amount</Th></tr></thead>
                  <tbody>{d.expenses!.by_category.map((c) => <Tr key={c.category}><Td>{c.category}</Td><Td align="right" className="tabular">{formatINR(c.amount)}</Td></Tr>)}</tbody>
                </Table>
              )}
            </section>
          )}
          {d.students.by_course.length > 0 && (
            <section>
              <h2 className="mb-2 text-[16px] font-semibold">Enrolments by course</h2>
              <Table>
                <thead><tr><Th>Course</Th><Th align="right">Enrolments</Th><Th align="right">Admitted</Th></tr></thead>
                <tbody>{d.students.by_course.map((c) => <Tr key={c.course__name}><Td>{c.course__name}</Td><Td align="right" className="tabular">{c.n}</Td><Td align="right" className="tabular">{c.admitted}</Td></Tr>)}</tbody>
              </Table>
            </section>
          )}
        </>
      )}
    </div>
  );
}
