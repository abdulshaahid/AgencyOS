"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  FolderKanban,
  Table,
  Calendar,
  LayoutGrid,
  ArrowLeft,
  Clock,
  CheckCircle2,
  Users,
  Building2,
  DollarSign,
} from "lucide-react";
import { KanbanBoard } from "@/components/kanban/KanbanBoard";
import { TaskTableView } from "@/components/tasks/TaskTableView";
import { TaskCalendarView } from "@/components/tasks/TaskCalendarView";
import { formatDate } from "@/lib/utils";
import { Role } from "@prisma/client";

interface ProjectWorkspaceViewProps {
  project?: any; // if provided, single project mode
  projects: any[];
  tasks: any[];
  departments: any[];
  employees: any[];
  currentUser: {
    id: string;
    role: Role;
  };
  title?: string;
  subtitle?: string;
}

export function ProjectWorkspaceView({
  project,
  projects,
  tasks,
  departments,
  employees,
  currentUser,
  title,
  subtitle,
}: ProjectWorkspaceViewProps) {
  const [activeView, setActiveView] = useState<"board" | "table" | "calendar" | "overview">("board");

  const completedCount = tasks.filter((t) => t.status === "COMPLETED").length;
  const progressPercent = tasks.length > 0 ? Math.round((completedCount / tasks.length) * 100) : 0;

  return (
    <div className="space-y-6">
      {/* Header & View Switcher (Image 4 inspired) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          {project && (
            <Link
              href="/projects"
              className="inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-white transition-colors mb-2"
            >
              <ArrowLeft size={13} />
              <span>All Projects</span>
            </Link>
          )}

          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              {project ? project.name : title || "Project Workspaces"}
            </h1>
            {project && (
              <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300 font-medium">
                {project.status}
              </span>
            )}
          </div>

          <p className="text-xs text-zinc-400 mt-1">
            {project
              ? `Client: ${project.client?.name} • Deadline: ${formatDate(project.deadline)}`
              : subtitle || "Unified task tracking across Kanban boards, database tables, and calendar views."}
          </p>
        </div>

        {/* View Switcher Tabs (Image 4 exact pill style: [田 Table] [||| Board] [🗓 Calendar]) */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs">
          {project && (
            <button
              onClick={() => setActiveView("overview")}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
                activeView === "overview"
                  ? "bg-[#222226] text-white"
                  : "text-zinc-500 hover:text-zinc-200"
              }`}
            >
              <LayoutGrid size={13} />
              <span>Overview</span>
            </button>
          )}

          <button
            onClick={() => setActiveView("board")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeView === "board"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-zinc-200"
            }`}
          >
            <FolderKanban size={13} />
            <span>Board</span>
          </button>

          <button
            onClick={() => setActiveView("table")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeView === "table"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-zinc-200"
            }`}
          >
            <Table size={13} />
            <span>Table</span>
          </button>

          <button
            onClick={() => setActiveView("calendar")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeView === "calendar"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-zinc-200"
            }`}
          >
            <Calendar size={13} />
            <span>Calendar</span>
          </button>
        </div>
      </div>

      {/* Single Project Overview Summary Tab */}
      {project && activeView === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-xl bg-[#141416] border border-white/[0.04]">
              <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
                <span>Deliverable Progress</span>
                <CheckCircle2 size={14} className="text-emerald-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-white">
                {progressPercent}%
              </div>
              <div className="text-[11px] text-zinc-500 mt-1">
                {completedCount} of {tasks.length} tasks completed
              </div>
            </div>

            <div className="p-4 rounded-xl bg-[#141416] border border-white/[0.04]">
              <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
                <span>Project Budget</span>
                <DollarSign size={14} className="text-zinc-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-white">
                ${Number(project.budget || 0).toLocaleString()}
              </div>
              <div className="text-[11px] text-zinc-500 mt-1">Contract value</div>
            </div>

            <div className="p-4 rounded-xl bg-[#141416] border border-white/[0.04]">
              <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
                <span>Estimated Hours</span>
                <Clock size={14} className="text-zinc-400" />
              </div>
              <div className="text-2xl font-bold font-mono text-white">
                {project.estimatedHours || 0}h
              </div>
              <div className="text-[11px] text-zinc-500 mt-1">Allocated effort</div>
            </div>

            <div className="p-4 rounded-xl bg-[#141416] border border-white/[0.04]">
              <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
                <span>Project Lead</span>
                <Users size={14} className="text-zinc-400" />
              </div>
              <div className="text-base font-semibold text-white truncate">
                {project.projectManager?.name || "Unassigned"}
              </div>
              <div className="text-[11px] text-zinc-500 mt-1">Delivery Lead</div>
            </div>
          </div>

          <div className="p-5 rounded-xl bg-[#141416] border border-white/[0.04] space-y-4">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Project Brief & Scope
            </h3>
            <p className="text-xs text-zinc-300 leading-relaxed max-w-3xl">
              {project.description || "Active production engagement with assigned engineering & design team members."}
            </p>

            <div className="pt-4 border-t border-white/[0.04] flex flex-wrap gap-6 text-xs text-zinc-400">
              <div>
                <span className="text-zinc-500">Client:</span>{" "}
                <span className="text-zinc-200 font-medium">{project.client?.name}</span>
              </div>
              <div>
                <span className="text-zinc-500">Contact Email:</span>{" "}
                <span className="text-zinc-200 font-mono">{project.client?.email || "—"}</span>
              </div>
              <div>
                <span className="text-zinc-500">Target Deadline:</span>{" "}
                <span className="text-zinc-200 font-mono">{formatDate(project.deadline)}</span>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Board View */}
      {activeView === "board" && (
        <KanbanBoard
          initialTasks={tasks}
          currentUser={currentUser}
          projects={projects}
          departments={departments}
          employees={employees}
        />
      )}

      {/* Table View */}
      {activeView === "table" && (
        <TaskTableView tasks={tasks} currentUser={currentUser} />
      )}

      {/* Calendar View */}
      {activeView === "calendar" && (
        <TaskCalendarView tasks={tasks} currentUser={currentUser} />
      )}
    </div>
  );
}
