"use client";

import { Suspense, useEffect, useState } from "react";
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
import { Callout, Card, IconBadge, type Hue } from "@/components/ui/card";
import { EmptyState, Skeleton, Tabs } from "@/components/ui/misc";
import { DepartmentView, MyDayView } from "@/features/dashboard/sales";
import { Donut, GrowBar, HoursChart, KpiCard, Ring, Rise, Segments, Sparkline } from "@/features/dashboard/widgets";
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
    <section className={cn("flex min-w-0 flex-col", className)}>
      <div className="mb-2 flex h-7 items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-[12px] font-medium text-subtle [&_svg]:size-3.5">{icon}{title}</h2>
        {href && <Link href={href} className="rounded-md px-1.5 py-0.5 text-[12px] text-subtle transition-colors duration-[20ms] hover:bg-hover hover:text-muted">{linkLabel}</Link>}
      </div>
      {children}
    </section>
  );
}

/** Notion list view: borderless rows, title left, properties right. */
function FocusList({ tasks, showAssignee, compact, className, empty = "You're clear — no open tasks need attention." }: { tasks: MiniTask[]; showAssignee?: boolean; compact?: boolean; className?: string; empty?: string }) {
  const { open } = useTaskPeek();
  if (!tasks.length) return <EmptyState icon={<CheckCircleIcon />} title="Nothing urgent" description={empty} className={cn("rounded-xl bg-card py-8", className)} />;
  return (
    <Card className={cn("flex flex-col p-1.5", className)}>
      {tasks.map((t, i) => (
        <button key={t.id} type="button" onClick={() => open(t.id)} style={{ animationDelay: `${240 + i * 40}ms` }}
          className="group flex min-h-[44px] w-full animate-rise items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-left transition-colors duration-150 hover:bg-card-hover">
          <span className="flex size-5 shrink-0 items-center justify-center"><PriorityIcon priority={t.priority} /></span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[14px] font-medium group-hover:text-primary">{t.title}</span>
            {compact && <span className="block truncate text-[12px] text-subtle">{t.project.name}</span>}
          </span>
          {!compact && <span className="hidden max-w-[180px] truncate text-[12px] text-muted md:block">{t.project.name}</span>}
          {!compact && <span className="hidden sm:block"><StatusBadge status={t.status} /></span>}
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

function LiveClock() {
  // Rendered only after dashboard data loads on the client, so no server/client clock mismatch.
  const [now, setNow] = useState(() => new Date());
  useEffect(() => { const t = setInterval(() => setNow(new Date()), 15_000); return () => clearInterval(t); }, []);
  return <span className="tabular">{format(now, "h:mm")}<span className="ml-1 text-[13px] font-medium text-muted">{format(now, "a")}</span></span>;
}

function AttendanceCard() {
  const { data } = useTodayAttendance();
  const { checkIn, checkOut } = useCheckInOut();
  const r = data?.record;
  return (
    <Card className="p-5">
      <CardTitle icon={<CalendarCheckIcon />} hue="green" aside={<span className="text-[22px] leading-none font-semibold tracking-[-0.02em]"><LiveClock /></span>}>Today</CardTitle>
      {!data ? <Skeleton className="mt-3 h-14" /> : data.on_leave ? (
        <p className="mt-3 text-[14px] text-muted">You&apos;re on approved leave today. Enjoy your time off.</p>
      ) : !r ? (
        <div className="mt-4">
          <p className="flex items-center gap-2 text-[13px] text-muted">
            <span className="relative flex size-2"><span className="absolute inline-flex size-full animate-ping rounded-full bg-warning opacity-60" /><span className="relative inline-flex size-2 rounded-full bg-warning" /></span>
            Not checked in · day starts {fmtTime(data.workday_start)}
          </p>
          <div className="mt-3 grid grid-cols-2 gap-2">
            <Button variant="primary" size="sm" loading={checkIn.isPending && checkIn.variables === "OFFICE"} onClick={() => checkIn.mutate("OFFICE")}><SignInIcon /> Office</Button>
            <Button size="sm" loading={checkIn.isPending && checkIn.variables === "REMOTE"} onClick={() => checkIn.mutate("REMOTE")}><LaptopIcon /> Remote</Button>
          </div>
        </div>
      ) : (
        <div className="mt-4 flex items-end justify-between gap-3">
          <div>
            <p className="text-[12px] text-muted">Checked in</p>
            <p className="mt-1 text-[20px] leading-none font-semibold tabular">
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
    <Link href="/time" className="flex flex-col rounded-xl">
      <Card className="flex-1 p-5 transition-[transform,box-shadow,background-color] duration-200 hover:-translate-y-0.5 hover:bg-card-hover hover:shadow-raise">
        <CardTitle icon={<ClockIcon />} hue="blue" aside={<Badge tone={st.tone}>{st.label}</Badge>}>This week</CardTitle>
        <div className="mt-4 flex items-center gap-4">
          <Ring value={ratio * 100} size={56} color={ratio > 1.1 ? "var(--warning)" : "var(--primary)"} />
          <div>
            <p className="text-[22px] leading-none font-semibold tabular">{fmtMinutes(d.week_minutes)}</p>
            <p className="mt-1.5 text-[12px] text-muted">of {fmtHours(d.capacity_minutes)} capacity</p>
          </div>
        </div>
      </Card>
    </Link>
  );
}

const C = { blue: "var(--c-blue)", purple: "var(--c-purple)", orange: "var(--c-orange)", red: "var(--c-red)", green: "var(--c-green)", gray: "var(--c-gray)" };

function EmployeeView({ d }: { d: Dashboard }) {
  const t = d.me.tasks;
  const week = d.me.hours_series.slice(-7).map((x) => x.minutes / 60);
  return (
    <>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Rise i={0}><KpiCard hue="blue" label="Open tasks" value={t.open} icon={<CheckSquareIcon />} href="/my-work"
          footer={<Segments parts={[{ label: "Doing", value: t.in_progress, color: C.blue }, { label: "Review", value: t.in_review, color: C.purple }, { label: "To do", value: Math.max(0, t.open - t.in_progress - t.in_review), color: C.gray }]} />} /></Rise>
        <Rise i={1}><KpiCard hue="purple" label="In review" value={t.in_review} icon={<TrayIcon />} hint="Waiting on reviewer"
          footer={<GrowBar value={t.open ? (t.in_review / t.open) * 100 : 0} color={C.purple} />} /></Rise>
        <Rise i={2}><KpiCard hue="orange" label="Changes requested" value={t.changes} icon={<FolderSimpleIcon />} tone={t.changes ? "warn" : "default"} hint={t.changes ? "Needs your attention" : "Nothing sent back"}
          footer={<GrowBar value={t.open ? (t.changes / t.open) * 100 : 0} color={C.orange} />} /></Rise>
        <Rise i={3}><KpiCard hue="red" label="Overdue" value={t.overdue} icon={<ClockIcon />} tone={t.overdue ? "danger" : "default"} hint={t.overdue ? `${Math.round((t.overdue / Math.max(1, t.open)) * 100)}% of open work` : "All on schedule"}
          footer={<Sparkline values={week} color={C.blue} />} /></Rise>
      </div>
      <div className="grid gap-10 xl:grid-cols-[1fr_320px] xl:gap-6">
        <Rise i={4} className="flex"><Section title="Focus" icon={<ListChecksIcon />} href="/my-work" className="flex-1"><FocusList tasks={d.me.focus} className="flex-1" /></Section></Rise>
        <Rise i={5} className="grid items-start gap-3 md:grid-cols-2 xl:flex xl:flex-col xl:items-stretch xl:pt-9 xl:[&>*:last-child]:flex-1">
          <AttendanceCard />
          <WeekCard d={d.me} />
        </Rise>
      </div>
      <Rise i={6}>
        <Section title="Hours logged" icon={<ChartBarIcon />} href="/time" linkLabel="Timesheet">
          <Card className="p-5"><HoursChart series={d.me.hours_series} title="Your hours" /></Card>
        </Section>
      </Rise>
    </>
  );
}

function ManagerView({ d }: { d: Dashboard }) {
  const p = d.portfolio!;
  const me = useMe();
  const done = p.projects.reduce((s, x) => s + x.done, 0);
  const total = p.projects.reduce((s, x) => s + x.total, 0);
  const avgPct = total ? (done / total) * 100 : 0;
  const week = p.hours_series.slice(-7).map((x) => x.minutes / 60);
  const t = p.tasks;
  return (
    <>
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <Rise i={0}><KpiCard hue="orange" label="Active projects" value={p.active_projects} icon={<FolderSimpleIcon />} href="/projects"
          hint={p.clients != null ? `${p.clients} active clients` : `${p.projects.length} in your portfolio`}
          footer={<div className="flex items-center gap-3"><Ring value={avgPct} size={40} color={C.orange} /><span className="text-[12px] leading-tight text-muted">average<br />completion</span></div>} /></Rise>
        <Rise i={1}><KpiCard hue="blue" label="Open tasks" value={t.open} icon={<CheckSquareIcon />} hint={`${t.in_progress} in progress`}
          footer={<Segments parts={[{ label: "Doing", value: t.in_progress, color: C.blue }, { label: "Review", value: t.in_review, color: C.purple }, { label: "To do", value: Math.max(0, t.open - t.in_progress - t.in_review), color: C.gray }]} />} /></Rise>
        <Rise i={2}><KpiCard hue="red" label="Overdue" value={t.overdue} icon={<ClockIcon />} tone={t.overdue ? "danger" : "default"}
          hint={t.overdue ? `${Math.round((t.overdue / Math.max(1, t.open)) * 100)}% of open tasks` : "Everything on schedule"}
          footer={<GrowBar value={t.open ? (t.overdue / t.open) * 100 : 0} color={C.red} />} /></Rise>
        <Rise i={3}><KpiCard hue="green" label="Hours this week" value={p.week_minutes} display={fmtHours} icon={<CalendarCheckIcon />} hint={`${p.completed_this_week} tasks completed`}
          footer={<Sparkline values={week} color={C.green} />} /></Rise>
      </div>

      <div className="grid gap-10 xl:grid-cols-[1fr_320px] xl:gap-6">
        <Rise i={4} className="flex min-w-0">
          <Section title="Projects" icon={<FolderSimpleIcon />} href="/projects" className="flex-1">
            <ProjectList projects={p.projects} />
          </Section>
        </Rise>
        <Rise i={5} className="grid items-start gap-3 md:grid-cols-2 xl:flex xl:flex-col xl:items-stretch xl:pt-9 xl:[&>*:last-child]:flex-1">
          <AttendanceCard />
          {d.people && <TeamToday p={d.people} />}
        </Rise>
      </div>

      <div className="grid gap-10 xl:grid-cols-[3fr_2fr] xl:gap-6">
        <Rise i={6} className="flex min-w-0">
          <Section title="Team hours" icon={<ChartBarIcon />} className="flex-1">
            <Card className="flex-1 p-5"><HoursChart series={p.hours_series} title="Team hours" /></Card>
          </Section>
        </Rise>
        <Rise i={7} className="flex min-w-0">
          <Section title="At risk" icon={<WarningIcon />} className="flex-1">
            <FocusList tasks={p.at_risk} showAssignee compact className="flex-1" empty="No overdue or blocked work across your projects." />
          </Section>
        </Rise>
      </div>

      {me.capabilities.log_time && d.me.focus.length > 0 && (
        <Rise i={8}><Section title="My tasks" icon={<ListChecksIcon />} href="/my-work"><FocusList tasks={d.me.focus} /></Section></Rise>
      )}
    </>
  );
}

type PortfolioProject = NonNullable<Dashboard["portfolio"]>["projects"][number];

const PROJECT_COLS = "grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-5 gap-y-2 sm:grid-cols-[minmax(0,1.5fr)_minmax(120px,1fr)_92px_96px]";

function ProjectList({ projects }: { projects: PortfolioProject[] }) {
  if (!projects.length) return <EmptyState icon={<FolderSimpleIcon />} title="No open projects" className="flex-1 rounded-xl bg-card py-8" />;
  const logged = projects.reduce((s, x) => s + x.logged_minutes, 0);
  const budget = projects.reduce((s, x) => s + x.budget_minutes, 0);
  const over = projects.filter((x) => x.budget_minutes && x.logged_minutes > x.budget_minutes).length;
  const late = projects.filter((x) => x.overdue > 0).length;
  return (
    <Card className="flex flex-1 flex-col p-1.5">
      <div className={cn(PROJECT_COLS, "hidden px-2.5 pt-2 pb-1.5 text-[11px] font-medium tracking-wide text-subtle uppercase sm:grid")}>
        <span>Project</span><span>Progress</span><span>Hours</span><span className="text-right">Status</span>
      </div>
      {projects.map((pr, i) => {
        const pct = pr.total ? (pr.done / pr.total) * 100 : 0;
        const used = pr.budget_minutes ? (pr.logged_minutes / pr.budget_minutes) * 100 : 0;
        return (
          <Link key={pr.id} href={`/projects/${pr.id}`} style={{ animationDelay: `${240 + i * 40}ms` }}
            className={cn(PROJECT_COLS, "group animate-rise rounded-lg px-2.5 py-2.5 transition-colors duration-150 hover:bg-card-hover")}>
            <div className="flex min-w-0 items-center gap-2.5">
              <ProjectIcon p={pr} size="sm" />
              <span className="min-w-0 shrink truncate text-[14px] font-medium group-hover:text-primary">{pr.name}</span>
              {pr.client && <span className="hidden min-w-0 shrink-[3] truncate text-[12px] text-subtle 2xl:inline">{pr.client}</span>}
            </div>
            <div className="order-last col-span-2 flex items-center gap-2.5 pl-[30px] sm:order-none sm:col-span-1 sm:pl-0">
              <GrowBar value={pct} color={pct === 100 ? "var(--c-green)" : "var(--primary)"} />
              <span className="w-9 shrink-0 text-right text-[12px] font-medium text-muted tabular">{Math.round(pct)}%</span>
            </div>
            <span className={cn("hidden text-[12px] tabular sm:block", used > 100 ? "font-medium text-danger-fg" : "text-muted")} title={`${fmtHours(pr.logged_minutes)} of ${fmtHours(pr.budget_minutes)}`}>
              {fmtHours(pr.logged_minutes)}<span className="text-subtle"> / {fmtHours(pr.budget_minutes)}</span>
            </span>
            <span className="text-right">
              {pr.overdue > 0 ? <Badge tone="red">{pr.overdue} overdue</Badge> : <Badge tone={PROJECT_STATUS[pr.status].tone}>{PROJECT_STATUS[pr.status].label}</Badge>}
            </span>
          </Link>
        );
      })}
      <div className="mx-1 mt-auto grid grid-cols-3 gap-2 pt-3">
        {([
          ["Budget used", budget ? `${Math.round((logged / budget) * 100)}%` : "–", budget ? (logged / budget) * 100 : 0, logged > budget ? "var(--c-red)" : "var(--c-blue)"],
          ["Over budget", `${over} of ${projects.length}`, (over / projects.length) * 100, "var(--c-orange)"],
          ["Projects with overdue work", `${late} of ${projects.length}`, (late / projects.length) * 100, "var(--c-red)"],
        ] as const).map(([label, value, bar, color]) => (
          <div key={label} className="rounded-lg bg-background px-3 py-2.5">
            <p className="truncate text-[11px] text-muted">{label}</p>
            <p className="mt-1 text-[15px] leading-none font-semibold tabular">{value}</p>
            <GrowBar value={bar} color={color} className="mt-2 h-1" />
          </div>
        ))}
      </div>
    </Card>
  );
}

function TeamToday({ p }: { p: NonNullable<Dashboard["people"]> }) {
  const onTime = Math.max(0, p.checked_in - p.late);
  const notIn = Math.max(0, p.headcount - p.checked_in - p.on_leave);
  const parts = [
    { label: "On time", value: onTime, color: "var(--c-green)" },
    { label: "Late", value: p.late, color: "var(--c-orange)" },
    { label: "On leave", value: p.on_leave, color: "var(--c-blue)" },
    { label: "Not in yet", value: notIn, color: "var(--c-gray-tag)" },
  ];
  return (
    <Card className="p-5">
      <CardTitle icon={<UsersIcon />} hue="purple" aside={<Link href="/attendance?view=team" className="flex items-center gap-1 text-[12px] text-subtle hover:text-muted">Details <ArrowRightIcon className="size-3" /></Link>}>Team today</CardTitle>
      <div className="mt-4 flex items-center gap-4">
        <Donut parts={parts} size={96}>
          <span className="text-[20px] leading-none font-semibold tabular">{p.checked_in}</span>
          <span className="mt-0.5 text-[11px] text-muted tabular">of {p.headcount}</span>
        </Donut>
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          {parts.map((x) => (
            <div key={x.label} className="flex items-center gap-2 text-[12px]">
              <span className="size-2 shrink-0 rounded-full" style={{ background: x.color }} />
              <span className="flex-1 truncate text-muted">{x.label}</span>
              <span className="font-semibold tabular">{x.value}</span>
            </div>
          ))}
        </div>
      </div>
      <p className="mt-3 text-[12px] text-subtle">{p.remote} working remotely</p>
      {p.upcoming_leave.length > 0 && (
        <div className="mt-4 border-t border-border pt-3">
          <p className="mb-1 text-[11px] font-medium tracking-wide text-subtle uppercase">Upcoming leave</p>
          {p.upcoming_leave.slice(0, 4).map((l) => (
            <div key={l.id} className="flex items-center gap-2 py-1 text-[13px]">
              <Avatar user={{ id: l.user_id, initials: l.initials, full_name: l.user }} size="xs" />
              <span className="flex-1 truncate">{l.user}</span>
              <span className="rounded-md bg-[var(--c-blue-bg)] px-1.5 py-0.5 text-[11px] text-[var(--c-blue)] tabular">{fmtShortDate(l.start_date)}{l.end_date !== l.start_date && ` – ${fmtShortDate(l.end_date)}`}</span>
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
        <Rise i={0}><KpiCard hue="purple" label="Headcount" value={p.headcount} icon={<UsersIcon />} href="/people" hint={`${p.remote} remote today`} /></Rise>
        <Rise i={1}><KpiCard hue="green" label="Checked in" value={p.checked_in} icon={<CalendarCheckIcon />} href="/attendance?view=team"
          hint={`${Math.round((p.checked_in / Math.max(1, p.headcount)) * 100)}% of the team`} footer={<GrowBar value={(p.checked_in / Math.max(1, p.headcount)) * 100} color={C.green} />} /></Rise>
        <Rise i={2}><KpiCard hue="red" label="Late today" value={p.late} icon={<ClockIcon />} tone={p.late ? "warn" : "default"} hint={p.late ? "Arrived after start time" : "Everyone on time"} /></Rise>
        <Rise i={3}><KpiCard hue="blue" label="On leave" value={p.on_leave} icon={<AirplaneTiltIcon />} href="/leave?view=team" hint={`${p.upcoming_leave.length} upcoming`} /></Rise>
      </div>
      <div className="grid items-start gap-10 xl:grid-cols-[1fr_320px] xl:gap-6">
        <Rise i={4}>
          <Section title="Upcoming leave" icon={<AirplaneTiltIcon />} href="/leave?view=team">
            <Card className="flex flex-col p-1.5">
              {p.upcoming_leave.length === 0 && <EmptyState icon={<AirplaneTiltIcon />} title="No upcoming leave" description="Approved leave in the next two weeks shows up here." />}
              {p.upcoming_leave.map((l) => (
                <div key={l.id} className="flex min-h-[40px] items-center gap-2.5 rounded-lg px-2.5 py-1.5 text-[14px] transition-colors duration-150 hover:bg-card-hover">
                  <Avatar user={{ id: l.user_id, initials: l.initials, full_name: l.user }} size="sm" />
                  <span className="min-w-0 flex-1 truncate font-medium">{l.user}</span>
                  <Badge tone="blue">{LEAVE_TYPE[l.type]}</Badge>
                  <span className="hidden w-32 text-right text-[12px] text-muted tabular sm:block">{fmtShortDate(l.start_date)} – {fmtShortDate(l.end_date)}</span>
                </div>
              ))}
            </Card>
          </Section>
        </Rise>
        <Rise i={5} className="grid gap-3 md:grid-cols-2 xl:flex xl:flex-col xl:pt-9">
          <AttendanceCard />
          <TeamToday p={p} />
        </Rise>
      </div>
    </>
  );
}
