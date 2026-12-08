"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  BuildingsIcon, CalendarIcon, ClockCounterClockwiseIcon, EnvelopeIcon, GaugeIcon, HashIcon, MoneyIcon, PencilSimpleIcon, PhoneIcon, ShieldIcon, UserIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate, fmtMinutes, formatINR } from "@/lib/format";
import { EMPLOYMENT_TYPE, roleTone } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { LeaveBalance, Paginated, Task, TimeEntry, User } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog, EmptyState, Prop, Skeleton } from "@/components/ui/misc";
import { Crumb } from "@/components/shell/crumb";
import { TaskTable } from "@/features/tasks/task-list";
import { UserFormDialog } from "@/features/people/user-form";
import { AccessPanel } from "@/features/people/access-panel";
import { Tabs } from "@/components/ui/misc";

export default function PersonPage() {
  const { id } = useParams<{ id: string }>();
  const uid = Number(id);
  const me = useMe();
  const qc = useQueryClient();
  const [editing, setEditing] = useState(false);
  const [toggling, setToggling] = useState(false);
  const user = useQuery({ queryKey: ["user", uid], queryFn: () => api.get<User>(`/users/${uid}`) });
  const reports = useQuery({ queryKey: ["users", "reports", uid], queryFn: () => api.get<Paginated<User>>("/users", { manager: uid, page_size: 100 }) });
  const isSelf = uid === me.id;
  const canSeeWork = isSelf || me.is_people_manager || hasPermission(me, "timesheets.view", "team"); // the API scopes the rest
  const [tab, setTab] = useState("profile");
  const tasks = useQuery({ queryKey: ["tasks", "person", uid], queryFn: () => api.get<Paginated<Task>>("/tasks", { assignee: uid, open: 1, page_size: 50 }), enabled: me.capabilities.view_projects });
  const time = useQuery({ queryKey: ["timesheet", "person", uid], queryFn: () => api.get<Paginated<TimeEntry>>("/time-entries", { user: isSelf ? "me" : uid, page_size: 8 }), enabled: canSeeWork, retry: false });
  const balance = useQuery({ queryKey: ["leave", "balance", uid], queryFn: () => api.get<LeaveBalance[]>("/leave/balance", isSelf ? undefined : { user: uid }), enabled: canSeeWork, retry: false });
  const toggle = useMutation({
    mutationFn: () => api.patch(`/users/${uid}`, { is_active: !user.data!.is_active }),
    onSuccess: () => { toast.success(user.data!.is_active ? "Account deactivated" : "Account reactivated"); setToggling(false); qc.invalidateQueries({ queryKey: ["user", uid] }); qc.invalidateQueries({ queryKey: ["users"] }); },
  });

  if (user.isError) return <EmptyState className="py-24" icon={<UserIcon />} title="Person not found" action={<Link href="/people"><Button>Back to directory</Button></Link>} />;
  const u = user.data;
  if (!u) return <div className="space-y-4"><Skeleton className="size-[72px] rounded-full" /><Skeleton className="h-8 w-64" /><Skeleton className="h-64" /></div>;
  const canManage = me.capabilities.manage_users; // the API refuses accounts with more access than yours
  const canSeeAccess = !isSelf && (canManage || me.capabilities.view_roles);

  return (
    <div>
      <Crumb label={u.full_name} />
      <header>
        <Avatar user={u} size="xl" />
        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
          <div className="min-w-0">
            <h1 className="text-[32px] leading-[1.2] font-bold sm:text-[40px]">{u.full_name}</h1>
            <p className="mt-1 text-[16px] text-muted">{u.job_title}{u.department && ` · ${u.department.name}`}</p>
          </div>
          {canManage && (
            <div className="flex gap-1">
              {!isSelf && <Button variant="ghost" size="sm" className={u.is_active ? "text-danger-fg" : undefined} onClick={() => setToggling(true)}>{u.is_active ? "Deactivate" : "Reactivate"}</Button>}
              <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>
            </div>
          )}
        </div>
      </header>

      {canSeeAccess && <Tabs className="mt-6" value={tab} onValueChange={setTab} items={[{ value: "profile", label: "Profile" }, { value: "access", label: "Access & security" }]} />}
      {tab === "access" && canSeeAccess ? <div className="mt-6"><AccessPanel user={u} /></div> : (
      <div className="mt-6 grid gap-10 lg:grid-cols-[minmax(0,1fr)_280px] lg:gap-12">
        <div className="flex min-w-0 flex-col gap-10">
          <div className="-ml-1.5 flex max-w-2xl flex-col">
            <Prop icon={<ShieldIcon />} label="Role">
              <span className="flex flex-wrap gap-1">{u.roles.length === 0 && <Badge tone="neutral">No role</Badge>}{u.roles.map((r) => <Badge key={`${r.id}-${r.department}-${r.business_unit}-${r.team}`} tone={roleTone(r.code)}>{r.name}{(r.business_unit || r.department || r.team) && ` · ${r.business_unit || r.department || r.team}`}</Badge>)}<Badge tone="neutral">{EMPLOYMENT_TYPE[u.employment_type]}</Badge>{!u.is_active && <Badge tone="red">Deactivated</Badge>}</span>
            </Prop>
            {(u.business_unit || u.team) && <Prop icon={<BuildingsIcon />} label="Unit">{[u.business_unit?.name, u.team?.name].filter(Boolean).join(" · ")}</Prop>}
            <Prop icon={<EnvelopeIcon />} label="Email"><a href={`mailto:${u.email}`} className="truncate underline decoration-[var(--border-strong)] underline-offset-2">{u.email}</a></Prop>
            {u.phone && <Prop icon={<PhoneIcon />} label="Phone">{u.phone}</Prop>}
            <Prop icon={<HashIcon />} label="Employee ID">{u.employee_code ?? <span className="text-subtle">Empty</span>}</Prop>
            <Prop icon={<UserIcon />} label="Reports to">{u.manager ? <Link href={`/people/${u.manager.id}`} className="flex items-center gap-1.5 hover:underline"><Avatar user={u.manager} size="xs" />{u.manager.full_name}</Link> : <span className="text-subtle">Empty</span>}</Prop>
            <Prop icon={<CalendarIcon />} label="Joined">{fmtDate(u.joined_on)}</Prop>
            <Prop icon={<GaugeIcon />} label="Capacity">{u.weekly_capacity_hours}h / week</Prop>
            {u.hourly_cost != null && <Prop icon={<MoneyIcon />} label="Hourly cost">{formatINR(u.hourly_cost, { decimals: 0 })}</Prop>}
            {u.last_login && <Prop icon={<ClockCounterClockwiseIcon />} label="Last active">{fmtDate(u.last_login, "d MMM, h:mm a")}</Prop>}
          </div>
          {me.capabilities.view_projects && (
            <section>
              <h2 className="mb-2 text-[20px] font-semibold">Open tasks</h2>
              <div>{!tasks.data ? <Skeleton className="h-24" /> : tasks.data.results.length === 0 ? <EmptyState title="No open tasks you can see" /> : <TaskTable tasks={tasks.data.results} />}</div>
            </section>
          )}
          {time.data && (
            <section>
              <h2 className="mb-2 text-[20px] font-semibold">Recent time</h2>
              <div className="rows">
                {time.data.results.length === 0 && <EmptyState title="No time logged" />}
                {time.data.results.map((e) => (
                  <div key={e.id} className="flex min-h-[37px] items-center gap-3 px-1 py-1.5 text-[14px]">
                    <span className="w-20 shrink-0 text-[12px] text-muted">{fmtDate(e.date, "EEE d MMM")}</span>
                    <span className="min-w-0 flex-1 truncate">{e.description} <span className="text-[12px] text-muted">· {e.project.name}</span></span>
                    <span className="tabular">{fmtMinutes(e.minutes)}</span>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
        <aside className="flex flex-col gap-6">
          {balance.data && (
            <Card className="p-4">
              <p className="mb-3 text-[13px] font-medium text-muted">Leave balance</p>
              <div className="grid grid-cols-2 gap-2">
                {balance.data.filter((b) => b.allowance > 0).map((b) => (
                  <div key={b.type} className="rounded-lg bg-background px-3 py-2.5">
                    <p className="text-[12px] text-muted">{b.label}</p>
                    <p className="text-[16px] font-semibold tabular">{b.remaining} <span className="text-[14px] font-normal text-subtle">/ {b.allowance}</span></p>
                  </div>
                ))}
              </div>
            </Card>
          )}
          {(reports.data?.results.length ?? 0) > 0 && (
            <div>
              <p className="mb-1 text-[12px] font-medium text-subtle">Direct reports · {reports.data!.results.length}</p>
              <ul>
                {reports.data!.results.map((r) => (
                  <li key={r.id}><Link href={`/people/${r.id}`} className="-mx-1.5 flex items-center gap-2 rounded-md px-1.5 py-1 text-[14px] hover-fill"><Avatar user={r} size="sm" /><span className="flex-1 truncate">{r.full_name}</span><span className="truncate text-[12px] text-muted">{r.job_title}</span></Link></li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>
      )}
      {canManage && <UserFormDialog open={editing} onOpenChange={setEditing} user={u} />}
      <ConfirmDialog open={toggling} onOpenChange={setToggling} title={u.is_active ? `Deactivate ${u.full_name}?` : `Reactivate ${u.full_name}?`}
        description={u.is_active ? "They'll lose access immediately. Their history is kept." : "They'll be able to sign in again."}
        confirmLabel={u.is_active ? "Deactivate" : "Reactivate"} danger={u.is_active} loading={toggle.isPending} onConfirm={() => toggle.mutate()} />
    </div>
  );
}
