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
} from "lucide-react";
import { getPriorityColor, formatDate } from "@/lib/utils";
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
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Manager Operations Workspace
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Department & team oversight for {manager?.headedDepartment?.name || "your assigned teams"}.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Link
            href="/projects"
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-[#2CCB8F] text-white rounded-lg hover:bg-[#24b07a] transition-colors shadow-xs"
          >
            <FolderKanban size={14} />
            <span>Open Kanban Board</span>
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E]">
          <div className="flex items-center justify-between text-[#888888] mb-1.5 text-xs">
            <span>Team Members</span>
            <Users size={14} />
          </div>
          <div className="text-2xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
            {teamMembers.length}
          </div>
          <div className="text-[11px] text-[#888888] mt-0.5">Assigned to your department</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E]">
          <div className="flex items-center justify-between text-[#888888] mb-1.5 text-xs">
            <span>Active Team Tasks</span>
            <FolderKanban size={14} />
          </div>
          <div className="text-2xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
            {activeTeamTasks}
          </div>
          <div className="text-[11px] text-[#888888] mt-0.5">Currently in progress</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E]">
          <div className="flex items-center justify-between text-[#888888] mb-1.5 text-xs">
            <span>Awaiting Review</span>
            <CheckCircle2 size={14} className="text-purple-600" />
          </div>
          <div className="text-2xl font-bold tracking-tight text-purple-600 dark:text-purple-400">
            {reviewList.length}
          </div>
          <div className="text-[11px] text-[#888888] mt-0.5">Requires manager review</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E]">
          <div className="flex items-center justify-between text-[#888888] mb-1.5 text-xs">
            <span>Pending Timesheets</span>
            <FileCheck2 size={14} className="text-blue-600" />
          </div>
          <div className="text-2xl font-bold tracking-tight text-blue-600 dark:text-blue-400">
            {pendingTimesheets.length}
          </div>
          <div className="text-[11px] text-[#888888] mt-0.5">Weekly submissions</div>
        </div>
      </div>

      {/* Main Review Section: Tasks Awaiting Approval */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] overflow-hidden">
        <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Task Deliverable Review Queue
            </h2>
            <p className="text-xs text-[#888888]">
              Submitted by team members for manager approval or revision
            </p>
          </div>
          <span className="text-xs font-mono font-medium text-purple-700 bg-purple-50 dark:bg-purple-950/40 dark:text-purple-300 px-2.5 py-0.5 rounded-full">
            {reviewList.length} pending
          </span>
        </div>

        {reviewList.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#888888]">
            ✨ All submitted tasks have been reviewed! No items pending in queue.
          </div>
        ) : (
          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {reviewList.map((task: any) => (
              <div
                key={task.id}
                className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-4 hover:bg-black/2 dark:hover:bg-white/2 transition-colors"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] font-mono text-[#888888]">{task.taskId}</span>
                    <span className="text-xs font-semibold text-[#202020] dark:text-neutral-100">
                      {task.title}
                    </span>
                    <span className={`text-[10px] px-1.5 py-0.2 rounded border font-medium ${getPriorityColor(task.priority)}`}>
                      {task.priority}
                    </span>
                  </div>
                  <div className="text-xs text-[#888888] flex items-center gap-2">
                    <span>Client: <strong className="font-medium text-neutral-700 dark:text-neutral-300">{task.project?.client?.name}</strong></span>
                    <span>•</span>
                    <span>Project: {task.project?.name}</span>
                    <span>•</span>
                    <span>Assignee: {task.assignments.map((a: any) => a.employee?.user?.name).join(", ") || "Unassigned"}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-shrink-0">
                  <button
                    disabled={loadingId === task.id}
                    onClick={() => handleApprove(task.id)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition-colors disabled:opacity-50"
                  >
                    <Check size={13} />
                    <span>Approve</span>
                  </button>

                  <button
                    disabled={loadingId === task.id}
                    onClick={() => handleRevision(task.id)}
                    className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-medium rounded-lg border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/30 transition-colors disabled:opacity-50"
                  >
                    <RotateCcw size={13} />
                    <span>Request Revision</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Team Directory & Pending Timesheets */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Team Members List */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Department Team Members
            </h2>
            <span className="text-xs text-[#888888]">{teamMembers.length} staff</span>
          </div>

          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {teamMembers.map((emp: any) => (
              <div key={emp.id} className="p-3.5 flex items-center justify-between text-xs hover:bg-black/2 dark:hover:bg-white/2">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-full bg-neutral-200 dark:bg-neutral-800 overflow-hidden flex items-center justify-center font-semibold text-xs">
                    {emp.user.avatar ? (
                      <img src={emp.user.avatar} alt={emp.user.name} className="w-full h-full object-cover" />
                    ) : (
                      emp.user.name.charAt(0)
                    )}
                  </div>
                  <div>
                    <div className="font-medium text-[#202020] dark:text-neutral-100">
                      {emp.user.name}
                    </div>
                    <div className="text-[11px] text-[#888888]">
                      {emp.designation} • <span className="font-mono">{emp.employeeId}</span>
                    </div>
                  </div>
                </div>
                <div className="text-right">
                  <span className="text-[10px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 font-medium">
                    {emp.employmentStatus.replace("_", " ")}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Pending Timesheets */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Timesheet Submissions
            </h2>
            <Link href="/timesheets" className="text-xs text-[#239B70] hover:underline flex items-center gap-1">
              Review timesheets <ArrowRight size={12} />
            </Link>
          </div>

          <div className="p-4 space-y-3">
            {pendingTimesheets.length === 0 ? (
              <div className="py-6 text-center text-xs text-[#888888]">
                No pending timesheets submitted today.
              </div>
            ) : (
              pendingTimesheets.map((ts: any) => (
                <div
                  key={ts.id}
                  className="p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between text-xs"
                >
                  <div>
                    <div className="font-medium text-[#202020] dark:text-neutral-100">
                      {ts.employee?.user?.name}
                    </div>
                    <div className="text-[11px] text-[#888888]">
                      Week: {formatDate(ts.weekStartDate)} - {formatDate(ts.weekEndDate)}
                    </div>
                  </div>
                  <Link
                    href="/timesheets"
                    className="px-2.5 py-1 text-xs bg-[#202020] dark:bg-white text-white dark:text-[#202020] rounded-md font-medium hover:opacity-90 transition-opacity"
                  >
                    Inspect
                  </Link>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

