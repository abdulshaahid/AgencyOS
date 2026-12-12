"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  BriefcaseIcon, BugBeetleIcon, CalendarIcon, CircleHalfIcon, ClockIcon, CurrencyInrIcon, FlagBannerIcon, GearIcon, HeadsetIcon, KanbanIcon, MagnifyingGlassIcon, PackageIcon, PercentIcon, PlusIcon, PulseIcon, SealCheckIcon, TableIcon, UserIcon, UsersIcon, WrenchIcon,
} from "@phosphor-icons/react";
import { api, ApiError } from "@/lib/api";
import { fmtDate, fmtHours, fmtMinutes, fmtRelative } from "@/lib/format";
import { PRIORITY, PROJECT_STATUS, TASK_STATUS } from "@/lib/meta";
import { useMe } from "@/lib/session";
import type { Activity, Paginated, Project, ProjectStatus, Task, TaskStatus } from "@/lib/types";
import { Avatar, AvatarStack } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/card";
import { EmptyState, FilterSelect, Prop, SearchInput, Segmented, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { cn } from "@/lib/cn";
import { TaskBoard } from "@/features/tasks/task-board";
import { TaskTable } from "@/features/tasks/task-list";
import { NewTaskDialog } from "@/features/tasks/task-form";
import { ProjectFormDialog } from "@/features/projects/project-form";
import { ProjectIcon } from "@/features/projects/project-icon";
import { RequireCapability } from "@/components/shell/guard";
import { Crumb } from "@/components/shell/crumb";
import { ShareButton } from "@/features/records/share";
import { Attachments } from "@/features/records/attachments";
import { BugsView, DeliverablesView, MilestonesView } from "@/features/projects/delivery";
import { FinanceView } from "@/features/projects/finance";
import { ProjectSupport } from "@/features/support/project-support";
import { BILLING_TYPE } from "@/lib/it";
import { Money } from "@/features/it/common";
import { useRouteParam } from "@/lib/route-param";

type View = "board" | "table" | "milestones" | "deliverables" | "bugs" | "finance" | "support" | "team" | "activity";
const IT_VIEWS: View[] = ["milestones", "deliverables", "bugs", "finance", "support"];

export default function ProjectPage() {
  return <RequireCapability cap="view_projects"><ProjectDetail /></RequireCapability>;
}

function ProjectDetail() {
  const id = useRouteParam();
  const pid = Number(id);
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const me = useMe();
  const it = !!me.features?.["it-projects"];
  const requested = (params.get("view") as View) || "board";
  const view: View = !it && IT_VIEWS.includes(requested) ? "board" : requested === "support" && !me.capabilities.view_support ? "board" : requested;
  const setView = (v: View) => {
    const sp = new URLSearchParams(params.toString());
    sp.set("view", v);
    router.replace(`${pathname}?${sp}`, { scroll: false });
  };

  const project = useQuery({ queryKey: ["project", pid], queryFn: () => api.get<Project>(`/projects/${pid}`) });
  const [editing, setEditing] = useState(false);
  const [newTask, setNewTask] = useState<TaskStatus | null>(null);

  if (project.isError) {
    return <EmptyState className="py-24" title={project.error instanceof ApiError && project.error.status === 404 ? "Project not found" : "Couldn't load project"}
      description="It may have been removed, or you're not a member." action={<Link href="/projects"><Button>Back to projects</Button></Link>} />;
  }
  const p = project.data;
  if (!p) return <div className="space-y-4"><Skeleton className="size-[52px]" /><Skeleton className="h-12 w-80" /><Skeleton className="h-40 max-w-xl" /><Skeleton className="h-96" /></div>;

  const pct = p.task_total ? (p.task_done / p.task_total) * 100 : 0;
  const budgetMin = Number(p.budget_hours) * 60;

  return (
    <div>
      <Crumb label={p.name} />
      <header>
        <ProjectIcon p={p} size="lg" />
        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
          <h1 className="min-w-0 text-[32px] leading-[1.2] font-bold sm:text-[40px]">{p.name}</h1>
          <div className="flex gap-1">
            {p.can_manage && <ShareButton entity="projects.project" objectId={p.id} label={p.name} />}
            {p.can_manage && <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><GearIcon /> Edit project</Button>}
          </div>
        </div>

        <div className="mt-4 flex max-w-2xl flex-col">
          <Prop icon={<CircleHalfIcon />} label="Status"><Badge tone={PROJECT_STATUS[p.status].tone}>{PROJECT_STATUS[p.status].label}</Badge></Prop>
          <Prop icon={<BriefcaseIcon />} label="Client">{p.client.name}</Prop>
          <Prop icon={<UserIcon />} label="Manager"><span className="flex min-w-0 items-center gap-1.5"><Avatar user={p.manager} size="xs" /><span className="truncate">{p.manager.full_name}</span></span></Prop>
          <Prop icon={<CalendarIcon />} label="Due">{fmtDate(p.due_date)}</Prop>
          <Prop icon={<PercentIcon />} label="Progress">
            <span className="flex w-full max-w-60 items-center gap-2"><Progress value={pct} /><span className="shrink-0 text-[12px] text-muted tabular">{p.task_done}/{p.task_total}</span></span>
          </Prop>
          <Prop icon={<ClockIcon />} label="Hours">
            <span className={cn("tabular", budgetMin && p.logged_minutes > budgetMin && "text-danger-fg")}>{fmtHours(p.logged_minutes)}{budgetMin > 0 && <span className="text-muted"> / {fmtHours(budgetMin)}</span>}</span>
          </Prop>
          <Prop icon={<UsersIcon />} label="Team"><AvatarStack users={[p.manager, ...p.members.filter((m) => m.id !== p.manager.id)]} max={6} /></Prop>
          {it && p.billing_type && (
            <Prop icon={<CurrencyInrIcon />} label="Billing">
              <span>{BILLING_TYPE[p.billing_type]}{p.contract_value !== undefined && Number(p.contract_value) > 0 && <> · <Money value={p.contract_value} /></>}{p.hourly_rate && <> · <Money value={p.hourly_rate} />/h</>}</span>
            </Prop>
          )}
          {it && (p.milestone_total ?? 0) > 0 && <Prop icon={<FlagBannerIcon />} label="Milestones"><span className="tabular">{p.milestone_done}/{p.milestone_total} done</span>{(p.open_issues ?? 0) > 0 && <span className="ml-2 text-[12px] text-muted">· {p.open_issues} open bug{p.open_issues === 1 ? "" : "s"}</span>}</Prop>}
          {it && p.qa_required && <Prop icon={<SealCheckIcon />} label="QA"><span className="text-muted">Tasks need a QA pass before Done</span></Prop>}
          {it && p.maintenance_until && <Prop icon={<WrenchIcon />} label="Maintenance"><span>Until {fmtDate(p.maintenance_until)}</span>{p.delivered_on && <span className="ml-2 text-[12px] text-muted">· delivered {fmtDate(p.delivered_on)}</span>}</Prop>}
        </div>
        {p.description && <p className="mt-4 max-w-3xl pt-4 text-[16px] leading-relaxed shadow-[inset_0_1px_0_var(--border)]">{p.description}</p>}
        <div className="mt-8 max-w-3xl"><Attachments entity="projects.project" objectId={p.id} canUpload={p.can_manage} /></div>
      </header>

      <div className="mt-10">
        <ViewBar views={<Segmented<View> value={view} onChange={setView} options={[
          { value: "board", label: "Board", icon: <KanbanIcon /> },
          { value: "table", label: "Table", icon: <TableIcon /> },
          ...(it ? [
            { value: "milestones" as View, label: "Milestones", icon: <FlagBannerIcon /> },
            { value: "deliverables" as View, label: "Deliverables", icon: <PackageIcon /> },
            { value: "bugs" as View, label: "Bugs", icon: <BugBeetleIcon /> },
            { value: "finance" as View, label: "Finance", icon: <CurrencyInrIcon /> },
            ...(me.capabilities.view_support ? [{ value: "support" as View, label: "Support", icon: <HeadsetIcon /> }] : []),
          ] : []),
          { value: "team", label: "Team", icon: <UsersIcon /> },
          { value: "activity", label: "Activity", icon: <PulseIcon /> },
        ]} />}>
          {(view === "board" || view === "table") && <Button variant="primary" size="sm" onClick={() => setNewTask("TODO")}><PlusIcon /> New</Button>}
        </ViewBar>
      </div>

      <div className="pt-3 animate-fade" key={view}>
        {(view === "board" || view === "table") && <TasksView project={p} view={view} onAdd={setNewTask} />}
        {view === "milestones" && <MilestonesView project={p} />}
        {view === "deliverables" && <DeliverablesView project={p} />}
        {view === "bugs" && <BugsView project={p} />}
        {view === "finance" && <FinanceView project={p} />}
        {view === "support" && <ProjectSupport project={p} />}
        {view === "team" && <TeamView project={p} />}
        {view === "activity" && <ActivityView projectId={p.id} />}
      </div>

      <NewTaskDialog open={newTask != null} onOpenChange={(o) => !o && setNewTask(null)} projectId={p.id} status={newTask ?? "TODO"} />
      {p.can_manage && <ProjectFormDialog open={editing} onOpenChange={setEditing} project={p} />}
    </div>
  );
}

function TasksView({ project, view, onAdd }: { project: Project; view: "board" | "table"; onAdd: (s: TaskStatus) => void }) {
  const me = useMe();
  const [assignee, setAssignee] = useState("");
  const [priority, setPriority] = useState("");
  const [search, setSearch] = useState("");
  const queryKey = ["tasks", "project", project.id];
  const q = useQuery({ queryKey, queryFn: () => api.get<Paginated<Task>>("/tasks", { project: project.id, page_size: 500 }) });
  const people = [project.manager, ...project.members.filter((m) => m.id !== project.manager.id)];

  const tasks = useMemo(() => {
    let t = q.data?.results ?? [];
    if (assignee === "me") t = t.filter((x) => x.assignee?.id === me.id);
    else if (assignee === "none") t = t.filter((x) => !x.assignee);
    else if (assignee) t = t.filter((x) => String(x.assignee?.id) === assignee);
    if (priority) t = t.filter((x) => x.priority === priority);
    if (search.trim()) {
      const s = search.toLowerCase();
      t = t.filter((x) => x.title.toLowerCase().includes(s) || x.code.toLowerCase().includes(s));
    }
    return t;
  }, [q.data, assignee, priority, search, me.id]);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-1.5">
        <SearchInput value={search} onChange={setSearch} placeholder="Filter tasks" />
        <FilterSelect label="Assignee" value={assignee} onChange={setAssignee}>
          <option value="">Everyone</option>
          <option value="me">Assigned to me</option>
          <option value="none">Unassigned</option>
          {people.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
        </FilterSelect>
        <FilterSelect label="Priority" value={priority} onChange={setPriority}>
          <option value="">Any priority</option>
          {Object.entries(PRIORITY).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </FilterSelect>
        <span className="ml-auto text-[12px] text-subtle tabular">{tasks.length} task{tasks.length === 1 ? "" : "s"}</span>
      </div>
      {q.isLoading ? (
        <div className="flex gap-4 overflow-hidden">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-80 w-[260px] shrink-0" />)}</div>
      ) : view === "board" ? (
        <TaskBoard tasks={tasks} queryKey={queryKey} canManage={project.can_manage} onAdd={onAdd} />
      ) : tasks.length === 0 ? (
        <EmptyState icon={<MagnifyingGlassIcon />} title="No tasks match" description="Try clearing the filters." />
      ) : (
        <TaskTable tasks={[...tasks].sort((a, b) => Object.keys(TASK_STATUS).indexOf(a.status) - Object.keys(TASK_STATUS).indexOf(b.status))} showProject={false} />
      )}
    </div>
  );
}

interface WorkloadRow { user: { id: number; full_name: string; initials: string; job_title: string }; open_tasks: number; done_tasks: number; estimate_hours: number; logged_minutes: number }

function TeamView({ project }: { project: Project }) {
  const q = useQuery({ queryKey: ["project", project.id, "workload"], queryFn: () => api.get<WorkloadRow[]>(`/projects/${project.id}/workload`) });
  if (!q.data) return <Skeleton className="h-64" />;
  const max = Math.max(1, ...q.data.map((r) => r.logged_minutes));
  return (
      <Table hide={{ md: [3, 4] }}>
        <thead><tr><Th icon={<UserIcon />}>Person</Th><Th align="right">Open tasks</Th><Th align="right">Done</Th><Th align="right">Open estimate</Th><Th icon={<ClockIcon />}>Hours logged</Th></tr></thead>
        <tbody>
          {q.data.map((r) => (
            <Tr key={r.user.id}>
              <Td>
                <Link href={`/people/${r.user.id}`} className="flex items-center gap-2">
                  <Avatar user={r.user} size="sm" />
                  <span className="whitespace-nowrap"><span className="font-medium">{r.user.full_name}</span><span className="ml-2 text-[12px] text-muted">{r.user.id === project.manager.id ? "Project manager" : r.user.job_title}</span></span>
                </Link>
              </Td>
              <Td align="right">{r.open_tasks}</Td>
              <Td align="right">{r.done_tasks}</Td>
              <Td align="right">{r.estimate_hours ? `${r.estimate_hours}h` : "—"}</Td>
              <Td>
                <div className="flex items-center gap-2">
                  <Progress value={(r.logged_minutes / max) * 100} className="w-32" />
                  <span className="text-[12px] tabular text-muted">{fmtMinutes(r.logged_minutes)}</span>
                </div>
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
  );
}

function describeActivity(a: Activity): React.ReactNode {
  const m = a.meta as Record<string, string | string[]>;
  switch (a.verb) {
    case "task.created": return <>created <b className="font-medium">{a.target_label}</b></>;
    case "task.status_changed":
      return <>moved <b className="font-medium">{a.target_label}</b> to <b className="font-medium">{TASK_STATUS[m.to as TaskStatus]?.label ?? m.to}</b></>;
    case "task.updated": return <>updated {Array.isArray(m.fields) ? m.fields.join(", ").replace(/_/g, " ") : ""} on <b className="font-medium">{a.target_label}</b></>;
    case "task.deleted": return <>deleted <b className="font-medium">{a.target_label}</b></>;
    case "project.created": return <>created the project</>;
    case "project.updated": return m.to ? <>changed status to <b className="font-medium">{PROJECT_STATUS[m.to as ProjectStatus]?.label ?? m.to}</b></> : <>updated project settings</>;
    default: return <>{a.verb.replace(".", " ").replace(/_/g, " ")} <b className="font-medium">{a.target_label}</b></>;
  }
}

function ActivityView({ projectId }: { projectId: number }) {
  const q = useQuery({ queryKey: ["project", projectId, "activity"], queryFn: () => api.get<Activity[]>(`/projects/${projectId}/activity`) });
  if (!q.data) return <Skeleton className="h-64" />;
  if (!q.data.length) return <EmptyState icon={<PulseIcon />} title="No activity yet" />;
  return (
    <ol className="max-w-3xl">
      {q.data.map((a) => (
        <li key={a.id} className="flex items-start gap-2.5 rounded-md px-1 py-2 text-[14px]">
          <Avatar user={a.actor} size="sm" className="mt-px" />
          <div className="min-w-0 flex-1">
            <p><span className="font-medium">{a.actor?.full_name ?? "System"}</span> <span className="text-muted">{describeActivity(a)}</span></p>
            <p className="mt-0.5 text-[12px] text-subtle">{fmtRelative(a.created_at)}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}
