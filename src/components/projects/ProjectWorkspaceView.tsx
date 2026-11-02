"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  FolderKanban,
  Table,
  Calendar,
  LayoutGrid,
  Plus,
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
import { formatDate, getPriorityColor, getStatusColor } from "@/lib/utils";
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
      {/* Header & View Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          {project && (
            <Link
              href="/projects"
              className="inline-flex items-center gap-1.5 text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white transition-colors mb-2"
            >
              <ArrowLeft size={13} />
              <span>All Projects</span>
            </Link>
          )}

          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
              {project ? project.name : title || "Project Workspaces & Tasks"}
            </h1>
            {project && (
              <span className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded border font-semibold ${getStatusColor(project.status)}`}>
                {project.status}
              </span>
            )}
          </div>

          <p className="text-xs text-[#888888] mt-1">
            {project
              ? `Client: ${project.client?.name} • Deadline: ${formatDate(project.deadline)}`
              : subtitle || "Unified task tracking across Kanban boards, database tables, and calendar views."}
          </p>
        </div>

        {/* View Switcher Tabs (Notion workspace style) */}
        <div className="flex items-center gap-1 p-1 rounded-lg bg-[#FAFAF9] dark:bg-[#1E1E1E] border border-[#EAEAEA] dark:border-[#303030] text-xs">
          {project && (
            <button
              onClick={() => setActiveView("overview")}
              className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
                activeView === "overview"
                  ? "bg-white dark:bg-[#2A2A2A] text-[#202020] dark:text-white shadow-xs"
                  : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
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
                ? "bg-white dark:bg-[#2A2A2A] text-[#202020] dark:text-white shadow-xs"
                : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            <FolderKanban size={13} />
            <span>Board</span>
          </button>

          <button
            onClick={() => setActiveView("table")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeView === "table"
                ? "bg-white dark:bg-[#2A2A2A] text-[#202020] dark:text-white shadow-xs"
                : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            <Table size={13} />
            <span>Table</span>
          </button>

          <button
            onClick={() => setActiveView("calendar")}
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeView === "calendar"
                ? "bg-white dark:bg-[#2A2A2A] text-[#202020] dark:text-white shadow-xs"
                : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            <Calendar size={13} />
            <span>Calendar</span>
          </button>
        </div>
      </div>

      {/* View 1: Project Overview (if in project detail mode) */}
      {project && activeView === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Completion Rate</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
                {progressPercent}%
              </div>
              <div className="text-[10px] text-[#888888]">{completedCount} of {tasks.length} tasks</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Estimated Hours</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
                {project.estimatedHours || 0}h
              </div>
              <div className="text-[10px] text-[#888888]">Allocated scope</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Project Budget</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
                ${project.budget ? project.budget.toLocaleString() : "—"}
              </div>
              <div className="text-[10px] text-[#888888]">Fixed / T&M cap</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Lead Manager</div>
              <div className="text-base font-semibold text-[#202020] dark:text-neutral-100 mt-1 truncate">
                {project.projectManager?.name || "Direct Assignment"}
              </div>
              <div className="text-[10px] text-[#888888]">{project.projectManager?.email}</div>
            </div>
          </div>

          <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-2">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Project Scope & Objectives
            </h2>
            <p className="text-xs text-[#666666] dark:text-[#999999] leading-relaxed">
              {project.description || "Detailed deliverable specifications tracked across tasks below."}
            </p>
          </div>
        </div>
      )}

      {/* View 2: Board View (Kanban) */}
      {activeView === "board" && (
        <KanbanBoard
          initialTasks={tasks}
          currentUser={currentUser}
          projects={projects}
          departments={departments}
          employees={employees}
        />
      )}

      {/* View 3: Table View (Notion Database) */}
      {activeView === "table" && (
        <TaskTableView tasks={tasks} currentUser={currentUser} />
      )}

      {/* View 4: Calendar View */}
      {activeView === "calendar" && (
        <TaskCalendarView tasks={tasks} currentUser={currentUser} />
      )}
    </div>
  );
}
