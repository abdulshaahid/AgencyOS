"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  BriefcaseIcon, CalendarIcon, ChartBarIcon, CircleHalfIcon, ClockIcon, FolderSimpleIcon, PercentIcon, PlusIcon, SquaresFourIcon, TableIcon, TextTIcon, UserIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { fmtHours, fmtShortDate } from "@/lib/format";
import { PROJECT_STATUS } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated, Project, ProjectStatus } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { AvatarStack, Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/card";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Segmented, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { ProjectFormDialog } from "@/features/projects/project-form";
import { ProjectIcon } from "@/features/projects/project-icon";
import { PortfolioView } from "@/features/projects/portfolio";

export default function ProjectsPage() {
  return <RequireCapability cap="view_projects"><Projects /></RequireCapability>;
}

function Projects() {
  const me = useMe();
  const router = useRouter();
  const [view, setView] = useState<"gallery" | "table" | "portfolio">("gallery");
  const it = !!me.features?.["it-projects"];
  const [status, setStatus] = useState("open");
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const q = useDebounced(search);
  const { data, isLoading } = useQuery({
    queryKey: ["projects", "list", status, q],
    queryFn: () => api.get<Paginated<Project>>("/projects", {
      page_size: 200, search: q, open: status === "open" ? 1 : undefined, status: status !== "open" && status !== "all" ? status : undefined,
    }),
  });
  const projects = data?.results ?? [];

  return (
    <div>
      <PageHeader
        icon={<FolderSimpleIcon />}
        title="Projects"
        description={hasPermission(me, "projects.view", "all") ? "All client projects" : hasPermission(me, "projects.view", "business_unit") ? "Projects in your department or business unit, plus ones shared with you" : hasPermission(me, "projects.create") ? "Projects you manage or are part of" : "Projects you're a member of"}
      >
        <ViewBar views={<Segmented value={view} onChange={setView} options={[{ value: "gallery", label: "Gallery", icon: <SquaresFourIcon /> }, { value: "table", label: "Table", icon: <TableIcon /> },
          ...(it ? [{ value: "portfolio" as const, label: "Portfolio", icon: <ChartBarIcon /> }] : [])]} />}>
          <FilterSelect label="Status" value={status} onChange={setStatus}>
            <option value="open">Open projects</option>
            <option value="all">All statuses</option>
            {(Object.keys(PROJECT_STATUS) as ProjectStatus[]).map((s) => <option key={s} value={s}>{PROJECT_STATUS[s].label}</option>)}
          </FilterSelect>
          <SearchInput value={search} onChange={setSearch} placeholder="Search projects" className="sm:w-44" />
          {me.capabilities.create_projects && <Button variant="primary" size="sm" onClick={() => setCreating(true)}><PlusIcon /> New</Button>}
        </ViewBar>
      </PageHeader>

      {view === "portfolio" ? <PortfolioView all={status === "all"} /> : isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-48" />)}</div>
      ) : projects.length === 0 ? (
        <EmptyState icon={<FolderSimpleIcon />} title="No projects found" description={search ? "Try a different search." : "Projects you're part of will appear here."}
          action={me.capabilities.create_projects && <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> New project</Button>} />
      ) : view === "gallery" ? (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {projects.map((p) => <ProjectCard key={p.id} p={p} />)}
        </div>
      ) : (
          <Table hide={{ md: [2, 4, 6], xl: [4] }}>
            <thead><tr><Th icon={<TextTIcon />}>Project</Th><Th icon={<BriefcaseIcon />}>Client</Th><Th icon={<CircleHalfIcon />}>Status</Th><Th icon={<UserIcon />}>Manager</Th><Th icon={<PercentIcon />}>Progress</Th><Th icon={<ClockIcon />} align="right">Hours</Th><Th icon={<CalendarIcon />}>Due</Th></tr></thead>
            <tbody>
              {projects.map((p) => {
                const pct = p.task_total ? (p.task_done / p.task_total) * 100 : 0;
                return (
                  <Tr key={p.id} onClick={() => router.push(`/projects/${p.id}`)}>
                    <Td><span className="flex items-center gap-2 font-medium whitespace-nowrap"><ProjectIcon p={p} size="sm" />{p.name}</span></Td>
                    <Td className="whitespace-nowrap">{p.client.name}</Td>
                    <Td><Badge tone={PROJECT_STATUS[p.status].tone}>{PROJECT_STATUS[p.status].label}</Badge></Td>
                    <Td><span className="flex items-center gap-1.5 whitespace-nowrap"><Avatar user={p.manager} size="xs" />{p.manager.full_name}</span></Td>
                    <Td><div className="flex w-32 items-center gap-2"><Progress value={pct} /><span className="text-[12px] text-muted tabular">{Math.round(pct)}%</span></div></Td>
                    <Td align="right">{fmtHours(p.logged_minutes)}</Td>
                    <Td className="whitespace-nowrap">{fmtShortDate(p.due_date)}</Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
      )}
      <ProjectFormDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function ProjectCard({ p }: { p: Project }) {
  const pct = p.task_total ? (p.task_done / p.task_total) * 100 : 0;
  const budget = Number(p.budget_hours) * 60;
  return (
    <Link href={`/projects/${p.id}`} className="group block rounded-xl">
      <div className="flex h-full flex-col rounded-xl bg-card p-4 transition-colors duration-150 hover:bg-card-hover">
        <div className="flex items-center gap-2">
          <ProjectIcon p={p} size="sm" />
          <p className="min-w-0 flex-1 truncate text-[14px] font-medium">{p.name}</p>
        </div>
        <div className="mt-3 flex flex-col gap-2 text-[12px]">
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge tone={PROJECT_STATUS[p.status].tone}>{PROJECT_STATUS[p.status].label}</Badge>
            {p.task_in_review > 0 && <Badge tone="violet">{p.task_in_review} in review</Badge>}
            {p.task_overdue > 0 && <Badge tone="red">{p.task_overdue} overdue</Badge>}
          </div>
          <span className="truncate text-muted">{p.client.name}</span>
          <div className="flex items-center gap-2">
            <Progress value={pct} tone={pct === 100 ? "good" : "primary"} />
            <span className="w-14 shrink-0 text-right text-muted tabular">{p.task_done}/{p.task_total}</span>
          </div>
          <span className="text-muted tabular">{fmtHours(p.logged_minutes)}{budget > 0 && ` of ${fmtHours(budget)}`} logged</span>
        </div>
        <div className="mt-auto flex items-center justify-between pt-3">
          <AvatarStack users={[p.manager, ...p.members.filter((m) => m.id !== p.manager.id)]} />
          {p.due_date && <span className="text-[12px] text-muted">Due {fmtShortDate(p.due_date)}</span>}
        </div>
      </div>
    </Link>
  );
}
