"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Users,
  CheckCircle2,
  Clock,
  AlertTriangle,
  FolderKanban,
  FileCheck2,
  CalendarCheck2,
  Plus,
  ArrowRight,
  Eye,
  Check,
  RotateCcw,
  ChevronDown,
} from "lucide-react";
import { formatDate } from "@/lib/utils";
import { approveTaskAction, requestTaskRevisionAction } from "@/lib/tasks/reviewActions";

interface ManagerDashboardProps {
  data: any;
}

export function ManagerDashboard({ data }: ManagerDashboardProps) {
  const {
    manager,
    teamMembers,
    activeTeamTasks,
    tasksUnderReview,
    overdueTasks,
    pendingTimesheets,
    recentTasks,
  } = data;

  const [reviewList, setReviewList] = useState(tasksUnderReview);
  const [loadingId, setLoadingId] = useState<string | null>(null);

  const handleApprove = async (taskId: string) => {
    setLoadingId(taskId);
    await approveTaskAction(taskId, "Approved by manager via quick dashboard review.");
    setReviewList((prev: any[]) => prev.filter((t: any) => t.id !== taskId));
    setLoadingId(null);
  };

  const handleRevision = async (taskId: string) => {
    const reason = prompt("Enter revision instructions for employee:", "Please review comments and update deliverable.");
    if (!reason) return;
    setLoadingId(taskId);
    await requestTaskRevisionAction(taskId, reason);
    setReviewList((prev: any[]) => prev.filter((t: any) => t.id !== taskId));
    setLoadingId(null);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2 text-xs text-zinc-500 mb-1">
            <span>{manager?.headedDepartment?.name || "Operations Team"}</span>
            <span>•</span>
            <span className="font-mono">{manager?.employeeId}</span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Manager Operations Workspace
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Department oversight, sprint review queue, and team timesheet approvals.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/projects"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white text-zinc-950 rounded-lg hover:bg-zinc-200 transition-colors"
          >
            <FolderKanban size={14} />
            <span>Open Kanban Board</span>
          </Link>
        </div>
      </div>

      {/* KPI Cards (Image 1 style) */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
        <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
          <div className="flex items-center justify-between text-zinc-400 mb-2 text-xs">
            <span className="flex items-center gap-1">Team Members <ChevronDown size={11} className="text-zinc-500" /></span>
            <Users size={14} className="text-zinc-500" />
          </div>
          <div className="text-2xl font-bold font-mono tracking-tight text-white">
            {teamMembers.length}
          </div>
          <div className="text-[11px] text-zinc-500 mt-1">Active team scope</div>
        </div>

        <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
          <div className="flex items-center justify-between text-zinc-400 mb-2 text-xs">
            <span className="flex items-center gap-1">Active Tasks <ChevronDown size={11} className="text-zinc-500" /></span>
            <FolderKanban size={14} className="text-zinc-500" />
          </div>
          <div className="text-2xl font-bold font-mono tracking-tight text-white">
            {activeTeamTasks}
          </div>
          <div className="text-[11px] text-emerald-400 font-medium mt-1">↗ In flight</div>
        </div>

        <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
          <div className="flex items-center justify-between text-zinc-400 mb-2 text-xs">
            <span className="flex items-center gap-1">Under Review <ChevronDown size={11} className="text-zinc-500" /></span>
            <FileCheck2 size={14} className="text-purple-400" />
          </div>
          <div className="text-2xl font-bold font-mono tracking-tight text-purple-400">
            {reviewList.length}
          </div>
          <div className="text-[11px] text-zinc-500 mt-1">Requires approval</div>
        </div>

        <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
          <div className="flex items-center justify-between text-zinc-400 mb-2 text-xs">
            <span className="flex items-center gap-1">Overdue Tasks <ChevronDown size={11} className="text-zinc-500" /></span>
            <AlertTriangle size={14} className="text-rose-400" />
          </div>
          <div className="text-2xl font-bold font-mono tracking-tight text-rose-400">
            {overdueTasks}
          </div>
          <div className="text-[11px] text-zinc-500 mt-1">Past target deadline</div>
        </div>
      </div>

      {/* Review Queue (Deliverables awaiting manager approval) */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-white">
              Deliverable Approval Queue
            </h2>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-400 font-medium">
              {reviewList.length} pending
            </span>
          </div>
          <span className="text-xs text-zinc-500">
            Approve deliverables or request revision with notes
          </span>
        </div>

        {reviewList.length === 0 ? (
          <div className="py-8 text-center text-xs text-zinc-500 border border-dashed border-white/[0.04] rounded-xl">
            No deliverables currently awaiting review in your team queue.
          </div>
        ) : (
          <div className="space-y-2">
            {reviewList.map((task: any) => (
              <div
                key={task.id}
                className="p-3.5 rounded-xl bg-[#161619] border border-white/[0.04] flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-zinc-500">{task.taskId}</span>
                    <span className="font-medium text-white text-xs">{task.title}</span>
                  </div>
                  <div className="text-[11px] text-zinc-400 mt-1 flex items-center gap-3">
                    <span>{task.project?.name}</span>
                    <span>•</span>
                    <span>Assignee: {task.assignments[0]?.employee?.user?.name || "Team member"}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-shrink-0">
                  <button
                    disabled={loadingId === task.id}
                    onClick={() => handleApprove(task.id)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-medium text-xs flex items-center gap-1.5 transition-colors disabled:opacity-50"
                  >
                    <Check size={13} />
                    <span>Approve</span>
                  </button>
                  <button
                    disabled={loadingId === task.id}
                    onClick={() => handleRevision(task.id)}
                    className="px-3 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 hover:bg-amber-500/20 font-medium text-xs flex items-center gap-1.5 transition-colors disabled:opacity-50"
                  >
                    <RotateCcw size={13} />
                    <span>Revision</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Team Members List (Image 4 borderless table style) */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-white">
            Team Members
          </h2>
          <Link
            href="/employees"
            className="text-xs text-zinc-400 hover:text-white flex items-center gap-1 transition-colors"
          >
            <span>View directory</span>
            <ArrowRight size={12} />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-2.5 px-3 font-normal">Team Member</th>
                <th className="py-2.5 px-3 font-normal">Designation</th>
                <th className="py-2.5 px-3 font-normal">Employee ID</th>
                <th className="py-2.5 px-3 font-normal">Active Tasks</th>
                <th className="py-2.5 px-3 font-normal text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {teamMembers.map((emp: any) => (
                <tr key={emp.id} className="hover:bg-white/[0.02] transition-colors">
                  <td className="py-3 px-3">
                    <div className="flex items-center gap-2.5">
                      <div className="w-6 h-6 rounded-full overflow-hidden bg-zinc-800 text-[10px] font-bold flex items-center justify-center text-zinc-300">
                        {emp.user?.avatar ? (
                          <img src={emp.user.avatar} alt={emp.user.name} className="w-full h-full object-cover" />
                        ) : (
                          emp.user?.name?.charAt(0) || "U"
                        )}
                      </div>
                      <span className="font-medium text-white">{emp.user?.name}</span>
                    </div>
                  </td>
                  <td className="py-3 px-3 text-zinc-400">{emp.designation || "Engineer"}</td>
                  <td className="py-3 px-3 font-mono text-zinc-500">{emp.employeeId}</td>
                  <td className="py-3 px-3 font-mono text-zinc-300">{emp.assignedTasks?.length || 0} tasks</td>
                  <td className="py-3 px-3 text-right">
                    <span className="inline-flex items-center gap-1.5 text-emerald-400 text-[11px]">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      Active
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
