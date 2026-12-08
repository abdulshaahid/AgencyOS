"use client";

import { Suspense } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { format } from "date-fns";
import {
  AirplaneTiltIcon, ArrowRightIcon, CalendarCheckIcon, ChartBarIcon, CheckCircleIcon, CheckSquareIcon, ClockIcon, FolderSimpleIcon, LaptopIcon, ListChecksIcon, SignInIcon, SignOutIcon, StampIcon, TrayIcon, UsersIcon, WarningIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtHours, fmtMinutes, fmtShortDate, fmtTime } from "@/lib/format";
import { LEAVE_TYPE, PROJECT_STATUS, TIMESHEET_STATUS } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { Priority, ProjectStatus, TaskStatus, TimesheetStatus } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout, Card, IconBadge, Progress, StatCard, type Hue } from "@/components/ui/card";
import { EmptyState, Skeleton, Tabs } from "@/components/ui/misc";
import { DepartmentView, MyDayView } from "@/features/dashboard/sales";
import { BarSeries, dailySeries } from "@/components/charts/bar-series";
import { useCheckInOut, useTodayAttendance } from "@/components/shell/check-in";
import { DueDate, PriorityIcon, StatusBadge } from "@/features/tasks/bits";
import { useTaskPeek } from "@/features/tasks/hooks";
import { ProjectIcon } from "@/features/projects/project-icon";

interface MiniTask {
  id: number; code: string; title: string; status: TaskStatus; priority: Priority; due_date: string | null;
  project: { id: number; name: string; color: string };
  assignee: { id: number; full_name: string; initials: string } | null;
}
interface Counts { open: number; in_progress: number; in_review: number; changes: number; overdue: number }
interface Dashboard {
  role: string;
  today: string;
  me: {
    tasks: Counts; focus: MiniTask[]; week_minutes: number; capacity_minutes: number; timesheet_status: TimesheetStatus;
    hours_series: { date: string; minutes: number }[];
  };
  approvals: { reviews: number; timesheets: number; leave: number; requests?: number };
  portfolio?: {
    active_projects: number; tasks: Counts; completed_this_week: number; week_minutes: number; clients?: number; headcount?: number;
    projects: { id: number; name: string; key: string; color: string; client: string; status: ProjectStatus; due_date: string | null; total: number; done: number; overdue: number; logged_minutes: number; budget_minutes: number }[];
    hours_series: { date: string; minutes: number }[];
    at_risk: MiniTask[];
  };
  people?: {
    headcount: number; checked_in: number; late: number; remote: number; on_leave: number;
    upcoming_leave: { id: number; user_id: number; user: string; initials: string; type: keyof typeof LEAVE_TYPE; start_date: string; end_date: string; days: number }[];
  };
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function DashboardPage() {
  return <Suspense fallback={<DashboardSkeleton />}><Dashboard /></Suspense>;
}

function Dashboard() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const f = me.features ?? {};
  // Sales/academy people get their "My day" (SRS 7.5); department heads also get the department view (SRS 7.4).
  const sales = !!(f.crm || f.academy || f["central-sales"]) && (me.capabilities.view_leads || me.capabilities.view_academy);
  const dept = sales && hasPermission(me, "dashboards.view", "team");
  const tabs = [
    ...(sales ? [{ value: "day", label: "My day" }] : []),
    ...(dept ? [{ value: "department", label: "Department" }] : []),
    { value: "overview", label: sales ? "Work & people" : "Overview" },
  ];
  const fallback = sales && !me.capabilities.view_projects ? "day" : "overview";
  const tab = tabs.some((t) => t.value === params.get("view")) ? params.get("view")! : fallback;
  const { data } = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Dashboard>("/dashboard") });

  return (
    <div>
      <div className="mb-8">
        <p className="text-[14px] text-muted">{format(new Date(), "EEEE, d MMMM")}</p>
        <h1 className="mt-1 text-[32px] leading-[1.2] font-bold sm:text-[40px]">
          {greeting()}, {me.first_name}
        </h1>
        {tabs.length > 1 && <Tabs className="mt-4" value={tab} onValueChange={(v) => router.replace(`${pathname}?view=${v}`, { scroll: false })} items={tabs} />}
      </div>

      <div className="flex flex-col gap-10">
        {data && <ApprovalsCallout a={data.approvals} />}
        {tab === "day" ? <MyDayView /> : tab === "department" ? <DepartmentView /> : !data ? <DashboardSkeleton /> : (
          data.portfolio ? <ManagerView d={data} /> : data.people && !me.capabilities.view_projects ? <HrView d={data} /> : <EmployeeView d={data} />
        )}
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="grid gap-8">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-[92px]" />)}</div>
      <div className="grid gap-8 xl:grid-cols-3"><Skeleton className="h-72 xl:col-span-2" /><Skeleton className="h-72" /></div>
    </div>
  );
}

function ApprovalsCallout({ a }: { a: Dashboard["approvals"] }) {
  const requests = a.requests ?? 0;
  const total = a.reviews + a.timesheets + a.leave + requests;
  if (!total) return null;
  const parts = [
    a.reviews && `${a.reviews} task review${a.reviews > 1 ? "s" : ""}`,
    a.timesheets && `${a.timesheets} timesheet${a.timesheets > 1 ? "s" : ""}`,
    a.leave && `${a.leave} leave request${a.leave > 1 ? "s" : ""}`,
    requests && `${requests} request${requests > 1 ? "s" : ""} (expenses, discounts, refunds…)`,
  ].filter(Boolean);
  return (
    <Callout icon={<StampIcon />}>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
        <p>
          <span className="font-semibold">{total} {total === 1 ? "item needs" : "items need"} your approval</span>
          <span className="text-muted"> — {parts.join(", ")}</span>
        </p>
        <Link href="/approvals" className="flex items-center gap-1 text-muted underline decoration-[var(--border-strong)] underline-offset-2 hover:text-foreground">
          Review <ArrowRightIcon className="size-3.5" />
        </Link>
      </div>
    </Callout>
  );
}

/** Notion Home-style section: small gray label with icon, optional link. */
function Section({ title, icon, href, linkLabel = "See all", children, className }: { title: React.ReactNode; icon?: React.ReactNode; href?: string; linkLabel?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={cn("min-w-0", className)}>
      <div className="mb-2 flex h-7 items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-[12px] font-medium text-subtle [&_svg]:size-3.5">{icon}{title}</h2>
        {href && <Link href={href} className="rounded-md px-1.5 py-0.5 text-[12px] text-subtle transition-colors duration-[20ms] hover:bg-hover hover:text-muted">{linkLabel}</Link>}
      </div>
      {children}
    </section>
  );
}

/** Notion list view: borderless rows, title left, properties right. */
function FocusList({ tasks, showAssignee, empty = "You're clear — no open tasks need attention." }: { tasks: MiniTask[]; showAssignee?: boolean; empty?: string }) {
  const { open } = useTaskPeek();
  if (!tasks.length) return <EmptyState icon={<CheckCircleIcon />} title="Nothing urgent" description={empty} className="rounded-xl bg-card py-8" />;
  return (
    <Card className="flex flex-col p-1.5">
      {tasks.map((t) => (
        <button key={t.id} type="button" onClick={() => open(t.id)} className="flex min-h-[40px] w-full items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left transition-colors duration-[20ms] hover:bg-card-hover">
          <span className="flex size-5 shrink-0 items-center justify-center"><PriorityIcon priority={t.priority} /></span>
          <span className="min-w-0 flex-1 truncate text-[14px] font-medium">{t.title}</span>
          <span className="hidden max-w-[180px] truncate text-[12px] text-muted md:block">{t.project.name}</span>
          <span className="hidden sm:block"><StatusBadge status={t.status} /></span>
          {showAssignee && <Avatar user={t.assignee} size="sm" />}
          <span className="w-[76px] shrink-0 text-right text-[12px]"><DueDate date={t.due_date} /></span>
        </button>
      ))}
    </Card>
  );
}

function CardTitle({ icon, children, aside, hue = "gray" }: { icon: React.ReactNode; children: React.ReactNode; aside?: React.ReactNode; hue?: Hue }) {
  return (
    <div className="flex items-center justify-between gap-2">
      <span className="flex items-center gap-2.5 text-[14px] font-semibold text-foreground">
        <IconBadge hue={hue} className="size-7 rounded-[9px] [&_svg]:size-[15px]">{icon}</IconBadge>{children}
      </span>
      {aside}
    </div>
  );
}

function AttendanceCard() {
  const { data } = useTodayAttendance();
  const { checkIn, checkOut } = useCheckInOut();
  const r = data?.record;
  return (
    <Card className="p-5">
      <CardTitle icon={<CalendarCheckIcon />} hue="green">Today</CardTitle>
      {!data ? <Skeleton className="mt-3 h-14" /> : data.on_leave ? (
        <p className="mt-3 text-[14px] text-muted">You&apos;re on approved leave today. Enjoy your time off.</p>
      ) : !r ? (
        <div className="mt-3">
          <p className="text-[14px] text-muted">You haven&apos;t checked in yet. The workday starts at {fmtTime(data.workday_start)}.</p>
          <div className="mt-3 flex gap-2">
            <Button variant="primary" size="sm" loading={checkIn.isPending && checkIn.variables === "OFFICE"} onClick={() => checkIn.mutate("OFFICE")}><SignInIcon /> Office</Button>
            <Button size="sm" loading={checkIn.isPending && checkIn.variables === "REMOTE"} onClick={() => checkIn.mutate("REMOTE")}><LaptopIcon /> Remote</Button>
          </div>
        </div>
      ) : (
        <div className="mt-3 flex items-end justify-between gap-3">
          <div>
            <p className="text-[24px] leading-none font-semibold tabular">
              {fmtTime(r.check_in)}{r.check_out && <span className="text-subtle"> – {fmtTime(r.check_out)}</span>}
            </p>
            <p className="mt-2 flex items-center gap-2 text-[12px] text-muted">
              <Badge tone={r.status === "LATE" ? "amber" : "green"}>{r.status === "LATE" ? "Late" : "On time"}</Badge>
              {r.mode === "REMOTE" ? "Remote" : "Office"}
            </p>
          </div>
          {!r.check_out && <Button size="sm" loading={checkOut.isPending} onClick={() => checkOut.mutate()}><SignOutIcon /> Check out</Button>}
        </div>
      )}
    </Card>
  );
}

function WeekCard({ d }: { d: Dashboard["me"] }) {
  const ratio = d.capacity_minutes ? d.week_minutes / d.capacity_minutes : 0;
  const st = TIMESHEET_STATUS[d.timesheet_status];
  return (
    <Link href="/time" className="block rounded-xl">
      <Card className="p-5 transition-colors duration-150 hover:bg-card-hover">
        <CardTitle icon={<ClockIcon />} hue="blue" aside={<Badge tone={st.tone}>{st.label}</Badge>}>This week</CardTitle>
        <p className="mt-3 text-[24px] leading-none font-semibold tabular">{fmtMinutes(d.week_minutes)}</p>
        <p className="mt-1.5 text-[12px] text-muted">of {fmtHours(d.capacity_minutes)} capacity · {Math.round(ratio * 100)}%</p>
        <Progress className="mt-4 h-2" value={ratio * 100} tone={ratio > 1.1 ? "warn" : "primary"} />
      </Card>
    </Link>
  );
}

function EmployeeView({ d }: { d: Dashboard }) {
  const t = d.me.tasks;
  return (
    <>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard hue="blue" label="Open tasks" value={t.open} icon={<CheckSquareIcon />} href="/my-work" />
        <StatCard hue="purple" label="In review" value={t.in_review} icon={<TrayIcon />} hint="Waiting on reviewer" />
        <StatCard hue="orange" label="Changes requested" value={t.changes} icon={<FolderSimpleIcon />} tone={t.changes ? "warn" : "default"} />
        <StatCard hue="red" label="Overdue" value={t.overdue} icon={<ClockIcon />} tone={t.overdue ? "danger" : "default"} />
      </div>
      <div className="grid gap-10 xl:grid-cols-[1fr_300px] xl:gap-8">
        <Section title="Focus" icon={<ListChecksIcon />} href="/my-work"><FocusList tasks={d.me.focus} /></Section>
        <div className="grid items-start gap-3 md:grid-cols-2 xl:flex xl:flex-col xl:pt-9">
          <AttendanceCard />
          <WeekCard d={d.me} />
        </div>
      </div>
      <Section title="Hours logged" icon={<ChartBarIcon />} href="/time" linkLabel="Timesheet">
        <Card className="p-5"><BarSeries title="Last 14 days" data={dailySeries(d.me.hours_series)} highlightLast /></Card>
      </Section>
    </>
  );
}

function ManagerView({ d }: { d: Dashboard }) {
  const p = d.portfolio!;
  const me = useMe();
  return (
    <>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard hue="orange" label="Active projects" value={p.active_projects} icon={<FolderSimpleIcon />} href="/projects" hint={p.clients != null ? `${p.clients} active clients` : undefined} />
        <StatCard hue="blue" label="Open tasks" value={p.tasks.open} icon={<CheckSquareIcon />} hint={`${p.tasks.in_progress} in progress`} />
        <StatCard hue="red" label="Overdue" value={p.tasks.overdue} icon={<ClockIcon />} tone={p.tasks.overdue ? "danger" : "default"} hint="Across your projects" />
        <StatCard hue="green" label="Hours this week" value={fmtHours(p.week_minutes)} icon={<CalendarCheckIcon />} hint={`${p.completed_this_week} tasks completed`} />
      </div>

      <div className="grid gap-10 xl:grid-cols-[1fr_300px] xl:gap-8">
        <Section title="Projects" icon={<FolderSimpleIcon />} href="/projects">
          <Card className="flex flex-col p-1.5">
            {p.projects.length === 0 && <EmptyState icon={<FolderSimpleIcon />} title="No open projects" />}
            {p.projects.map((pr) => {
              const pct = pr.total ? (pr.done / pr.total) * 100 : 0;
              const budget = pr.budget_minutes ? (pr.logged_minutes / pr.budget_minutes) * 100 : 0;
              return (
                <Link key={pr.id} href={`/projects/${pr.id}`} className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1.5 rounded-lg px-2.5 py-2.5 transition-colors duration-[20ms] hover:bg-card-hover sm:grid-cols-[1.4fr_1fr_100px_110px]">
                  <div className="flex min-w-0 items-center gap-2">
                    <ProjectIcon p={pr} size="sm" />
                    <span className="truncate text-[14px] font-medium">{pr.name}</span>
                    <span className="hidden truncate text-[12px] text-subtle lg:inline">{pr.client}</span>
                  </div>
                  <div className="order-last col-span-2 flex items-center gap-2 pl-8 sm:order-none sm:col-span-1 sm:pl-0">
                    <Progress value={pct} tone={pct === 100 ? "good" : "primary"} />
                    <span className="w-9 text-right text-[12px] text-muted tabular">{Math.round(pct)}%</span>
                  </div>
                  <span className={cn("hidden text-[12px] tabular sm:block", budget > 100 ? "text-danger-fg" : "text-muted")}>
                    {fmtHours(pr.logged_minutes)} / {fmtHours(pr.budget_minutes)}
                  </span>
                  <span className="text-right">
                    {pr.overdue > 0 ? <Badge tone="red">{pr.overdue} overdue</Badge> : <Badge tone={PROJECT_STATUS[pr.status].tone}>{PROJECT_STATUS[pr.status].label}</Badge>}
                  </span>
                </Link>
              );
            })}
          </Card>
        </Section>
        <div className="grid items-start gap-3 md:grid-cols-2 xl:flex xl:flex-col xl:pt-9">
          <AttendanceCard />
          {d.people && <TeamToday p={d.people} />}
        </div>
      </div>

      <div className="grid gap-10 xl:grid-cols-2 xl:gap-8">
        <Section title="Team hours" icon={<ChartBarIcon />}>
          <Card className="p-5"><BarSeries title="Last 14 days" data={dailySeries(p.hours_series)} highlightLast /></Card>
        </Section>
        <Section title="At risk" icon={<WarningIcon />}>
          <FocusList tasks={p.at_risk} showAssignee empty="No overdue or blocked work across your projects." />
        </Section>
      </div>

      {me.capabilities.log_time && d.me.focus.length > 0 && (
        <Section title="My tasks" icon={<ListChecksIcon />} href="/my-work"><FocusList tasks={d.me.focus} /></Section>
      )}
    </>
  );
}

function TeamToday({ p }: { p: NonNullable<Dashboard["people"]> }) {
  return (
    <Card className="p-5">
      <CardTitle icon={<UsersIcon />} hue="purple" aside={<Link href="/attendance?view=team" className="text-[12px] text-subtle hover:text-muted">Details</Link>}>Team today</CardTitle>
      <div className="mt-4 grid grid-cols-3 gap-2">
        {([["In", p.checked_in], ["Late", p.late], ["On leave", p.on_leave]] as const).map(([l, v]) => (
          <div key={l} className="rounded-lg bg-background px-2.5 py-2.5">
            <p className="text-[12px] whitespace-nowrap text-muted">{l}</p>
            <p className="mt-1.5 text-[20px] leading-none font-semibold tabular">{v}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-[12px] text-muted">{p.checked_in} of {p.headcount} checked in · {p.remote} remote</p>
      {p.upcoming_leave.length > 0 && (
        <div className="mt-4 rounded-lg bg-background px-3 py-2.5">
          <p className="mb-1 text-[12px] font-medium text-muted">Upcoming leave</p>
          {p.upcoming_leave.slice(0, 4).map((l) => (
            <div key={l.id} className="flex items-center gap-2 py-1 text-[14px]">
              <Avatar user={{ id: l.user_id, initials: l.initials, full_name: l.user }} size="xs" />
              <span className="flex-1 truncate">{l.user}</span>
              <span className="text-[12px] text-muted tabular">{fmtShortDate(l.start_date)}{l.end_date !== l.start_date && ` – ${fmtShortDate(l.end_date)}`}</span>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

function HrView({ d }: { d: Dashboard }) {
  const p = d.people!;
  return (
    <>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard hue="purple" label="Headcount" value={p.headcount} icon={<UsersIcon />} href="/people" />
        <StatCard hue="green" label="Checked in" value={p.checked_in} icon={<CalendarCheckIcon />} hint={`${p.remote} remote`} href="/attendance?view=team" />
        <StatCard hue="red" label="Late today" value={p.late} icon={<ClockIcon />} tone={p.late ? "warn" : "default"} />
        <StatCard hue="blue" label="On leave" value={p.on_leave} icon={<AirplaneTiltIcon />} href="/leave?view=team" />
      </div>
      <div className="grid gap-10 xl:grid-cols-[1fr_300px] xl:gap-8">
        <Section title="Upcoming leave" icon={<AirplaneTiltIcon />} href="/leave?view=team">
          <Card className="flex flex-col p-1.5">
            {p.upcoming_leave.length === 0 && <EmptyState icon={<AirplaneTiltIcon />} title="No upcoming leave" description="Approved leave in the next two weeks shows up here." />}
            {p.upcoming_leave.map((l) => (
              <div key={l.id} className="flex min-h-[40px] items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[14px]">
                <Avatar user={{ id: l.user_id, initials: l.initials, full_name: l.user }} size="sm" />
                <span className="min-w-0 flex-1 truncate font-medium">{l.user}</span>
                <Badge tone="blue">{LEAVE_TYPE[l.type]}</Badge>
                <span className="hidden w-32 text-right text-[12px] text-muted tabular sm:block">{fmtShortDate(l.start_date)} – {fmtShortDate(l.end_date)}</span>
              </div>
            ))}
          </Card>
        </Section>
        <div className="md:max-xl:max-w-[50%] xl:pt-9"><AttendanceCard /></div>
      </div>
    </>
  );
}
