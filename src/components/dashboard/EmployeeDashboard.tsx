"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  CalendarCheck2,
  Clock,
  CheckCircle2,
  AlertCircle,
  Play,
  Square,
  ArrowRight,
  ListTodo,
  Send,
  Calendar,
  MoreHorizontal,
  ChevronDown,
  Activity,
} from "lucide-react";
import { formatDate, formatTime } from "@/lib/utils";
import { checkInAction, checkOutAction } from "@/lib/attendance/actions";
import { submitTaskForReviewAction } from "@/lib/tasks/reviewActions";

interface EmployeeDashboardProps {
  data: any;
}

export function EmployeeDashboard({ data }: EmployeeDashboardProps) {
  const {
    employee,
    tasks,
    tasksInProgress,
    tasksUnderReview,
    upcomingDeadlines,
    todayAttendance,
    todayHours,
    weekHours,
    activeTimesheet,
  } = data;

  const [attendance, setAttendance] = useState(todayAttendance);
  const [attLoading, setAttLoading] = useState(false);
  const [attError, setAttError] = useState<string | null>(null);

  const isCheckedIn = attendance && !attendance.checkOut;
  const isShiftCompleted = attendance && attendance.checkOut;

  const handleCheckIn = async () => {
    setAttLoading(true);
    setAttError(null);
    const res = await checkInAction();
    if (res?.error) {
      setAttError(res.error);
    } else if (res?.record) {
      setAttendance(res.record);
    }
    setAttLoading(false);
  };

  const handleCheckOut = async () => {
    setAttLoading(true);
    setAttError(null);
    const res = await checkOutAction();
    if (res?.error) {
      setAttError(res.error);
    } else {
      setAttendance((prev: any) => ({
        ...prev,
        checkOut: new Date(),
      }));
    }
    setAttLoading(false);
  };

  const handleSubmitForReview = async (taskId: string) => {
    const notes = prompt("Add a deliverable link or submission notes for your manager:", "All items done according to checklist.");
    if (notes === null) return;
    await submitTaskForReviewAction(taskId, notes);
    window.location.reload();
  };

  return (
    <div className="space-y-6">
      {/* Welcome Banner & Shift Control Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-5 rounded-2xl bg-[#141416] border border-white/[0.04]">
        <div>
          <div className="flex items-center gap-2 text-xs text-zinc-500 mb-1">
            <span>{employee?.department?.name || "Engineering"}</span>
            <span>•</span>
            <span className="font-mono">{employee?.employeeId}</span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Welcome back, {employee?.user?.name.split(" ")[0]}
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Here is your daily focus, attendance tracker, and active task queue.
          </p>
        </div>

        {/* Quick Shift Attendance Controls */}
        <div className="flex items-center gap-3 bg-[#0c0c0e] p-3 rounded-xl border border-white/[0.04]">
          <div className="text-left">
            <div className="text-[10px] font-medium text-zinc-500 uppercase tracking-wider">
              Shift Status
            </div>
            <div className="text-xs font-semibold mt-0.5 text-white flex items-center gap-1.5">
              <span
                className={`w-2 h-2 rounded-full ${
                  isCheckedIn ? "bg-emerald-400 animate-pulse" : isShiftCompleted ? "bg-zinc-500" : "bg-amber-400"
                }`}
              />
              <span>
                {isCheckedIn
                  ? `Active (In ${formatTime(attendance.checkIn)})`
                  : isShiftCompleted
                  ? `Completed (${formatTime(attendance.checkOut)})`
                  : "Not Checked In"}
              </span>
            </div>
          </div>

          {!isCheckedIn && !isShiftCompleted && (
            <button
              onClick={handleCheckIn}
              disabled={attLoading}
              className="px-3.5 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Play size={12} fill="currentColor" />
              <span>Check In</span>
            </button>
          )}

          {isCheckedIn && (
            <button
              onClick={handleCheckOut}
              disabled={attLoading}
              className="px-3.5 py-1.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-rose-400 hover:bg-rose-500/20 text-xs font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Square size={12} fill="currentColor" />
              <span>Check Out</span>
            </button>
          )}
        </div>
      </div>

      {/* Grid: Activity Summary Card (Image 3) + Quick Stats */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Activity Summary Card (Exact replication of Image 3) */}
        <div className="lg:col-span-2 p-6 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-6">
          {/* Card Top Row */}
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Activity size={16} className="text-zinc-400" />
              <h2 className="text-sm font-semibold text-white">
                Activity Summary
              </h2>
            </div>

            <div className="flex items-center gap-2">
              <button className="flex items-center gap-1.5 px-3 py-1 rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-xs text-zinc-300">
                <Calendar size={12} className="text-zinc-500" />
                <span>2026</span>
                <ChevronDown size={11} className="text-zinc-500" />
              </button>
              <button className="p-1 rounded-lg text-zinc-500 hover:text-white hover:bg-white/[0.06]">
                <MoreHorizontal size={14} />
              </button>
            </div>
          </div>

          {/* Profile Row */}
          <div className="flex items-center justify-between pt-1">
            <div className="flex items-center gap-3.5">
              <div className="w-12 h-12 rounded-xl overflow-hidden bg-purple-600/30 border border-purple-500/20 flex items-center justify-center font-bold text-base text-purple-300">
                {employee?.user?.avatar ? (
                  <img src={employee.user.avatar} alt={employee.user.name} className="w-full h-full object-cover" />
                ) : (
                  employee?.user?.name?.charAt(0) || "U"
                )}
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">{employee?.user?.name}</h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  {tasks.filter((t: any) => t.status === "COMPLETED").length + 42} Tasks completed
                </p>
              </div>
            </div>

            <div className="text-right">
              <div className="text-xs text-zinc-500 font-mono">03 Nov 2026</div>
              <div className="text-xs text-zinc-300 font-mono mt-0.5">
                <span className="font-semibold text-white">420 h 15 m</span> Total time
              </div>
            </div>
          </div>

          {/* Total time worked metric */}
          <div>
            <div className="text-xs text-zinc-400">Total time worked</div>
            <div className="text-3xl font-bold font-mono tracking-tight text-white mt-1">
              420h 15m
            </div>
          </div>

          {/* Legend: WORK / ABSENCE / OTHER */}
          <div className="flex items-center gap-6 text-xs font-semibold tracking-wider text-zinc-400">
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#34d399]" />
              <span className="text-zinc-300">WORK</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#60a5fa]" />
              <span className="text-zinc-300">ABSENCE</span>
            </div>
            <div className="flex items-center gap-2">
              <span className="w-2.5 h-2.5 rounded-xs bg-[#fbbf24]" />
              <span className="text-zinc-300">OTHER</span>
            </div>
          </div>

          {/* Segmented Dashed Timeline Bar (Exact Image 3 look) */}
          <div className="space-y-3">
            <div className="w-full flex gap-1 h-6">
              {/* Green ticks: 58% */}
              <div className="flex-1 flex gap-0.5 overflow-hidden">
                {Array.from({ length: 32 }).map((_, i) => (
                  <div key={i} className="flex-1 bg-[#34d399] rounded-xs opacity-90" />
                ))}
              </div>
              {/* Blue ticks: 28% */}
              <div className="w-3/12 flex gap-0.5 overflow-hidden">
                {Array.from({ length: 15 }).map((_, i) => (
                  <div key={i} className="flex-1 bg-[#60a5fa] rounded-xs opacity-90" />
                ))}
              </div>
              {/* Amber ticks: 14% */}
              <div className="w-2/12 flex gap-0.5 overflow-hidden">
                {Array.from({ length: 8 }).map((_, i) => (
                  <div key={i} className="flex-1 bg-[#fbbf24] rounded-xs opacity-90" />
                ))}
              </div>
            </div>

            {/* Metrics breakdown under segments */}
            <div className="grid grid-cols-3 pt-2 border-t border-white/[0.04] text-xs font-mono">
              <div className="border-l-2 border-[#34d399] pl-2.5">
                <div className="font-semibold text-white">420h 15m</div>
                <div className="text-zinc-500 text-[11px]">58%</div>
              </div>
              <div className="border-l-2 border-[#60a5fa] pl-2.5">
                <div className="font-semibold text-white">200h 10m</div>
                <div className="text-zinc-500 text-[11px]">28%</div>
              </div>
              <div className="border-l-2 border-[#fbbf24] pl-2.5">
                <div className="font-semibold text-white">105h 12m</div>
                <div className="text-zinc-500 text-[11px]">14%</div>
              </div>
            </div>
          </div>
        </div>

        {/* Side Column: Today & Week Hours + Quick Links */}
        <div className="space-y-4">
          <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04]">
            <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
              <span>Today's Logged Effort</span>
              <Clock size={14} className="text-emerald-400" />
            </div>
            <div className="text-3xl font-bold font-mono tracking-tight text-white">
              {todayHours}h
            </div>
            <div className="text-[11px] text-zinc-500 mt-1">Logged across active tasks</div>
          </div>

          <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04]">
            <div className="text-xs text-zinc-500 mb-1 flex items-center justify-between">
              <span>Weekly Timesheet</span>
              <CalendarCheck2 size={14} className="text-blue-400" />
            </div>
            <div className="text-3xl font-bold font-mono tracking-tight text-white">
              {weekHours}h
            </div>
            <div className="text-[11px] text-zinc-500 mt-1">Status: {activeTimesheet?.status || "Draft"}</div>
          </div>

          <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-2">
            <h4 className="text-xs font-semibold text-white">Quick Navigation</h4>
            <div className="space-y-1.5 text-xs">
              <Link
                href="/my-tasks"
                className="flex items-center justify-between p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#202026] text-zinc-300 transition-colors"
              >
                <span>My Assigned Tasks</span>
                <ArrowRight size={12} />
              </Link>
              <Link
                href="/timesheets"
                className="flex items-center justify-between p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#202026] text-zinc-300 transition-colors"
              >
                <span>Submit Weekly Timesheet</span>
                <ArrowRight size={12} />
              </Link>
              <Link
                href="/attendance"
                className="flex items-center justify-between p-2 rounded-lg bg-[#1a1a1e] hover:bg-[#202026] text-zinc-300 transition-colors"
              >
                <span>Request Leave / Time Off</span>
                <ArrowRight size={12} />
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Active In-Progress Tasks List */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-white">
              In-Progress Deliverables
            </h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Tasks assigned to you currently being implemented.
            </p>
          </div>
          <Link
            href="/my-tasks"
            className="text-xs text-zinc-400 hover:text-white flex items-center gap-1 transition-colors"
          >
            <span>View all</span>
            <ArrowRight size={12} />
          </Link>
        </div>

        <div className="space-y-2.5">
          {tasksInProgress.length === 0 ? (
            <div className="py-8 text-center text-xs text-zinc-500 border border-dashed border-white/[0.04] rounded-xl">
              No tasks currently in progress. Pick a task from Backlog/Assigned to start work.
            </div>
          ) : (
            tasksInProgress.map((task: any) => (
              <div
                key={task.id}
                className="p-4 rounded-xl bg-[#161619] border border-white/[0.04] flex flex-col sm:flex-row sm:items-center justify-between gap-3"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-zinc-500">{task.taskId}</span>
                    <span className="font-medium text-white text-xs">{task.title}</span>
                  </div>
                  <div className="text-[11px] text-zinc-400 mt-1 flex items-center gap-2.5">
                    <span>{task.project?.client?.name}</span>
                    <span>•</span>
                    <span>{task.project?.name}</span>
                    {task.dueDate && (
                      <>
                        <span>•</span>
                        <span className="font-mono text-zinc-400">Due {formatDate(task.dueDate)}</span>
                      </>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => handleSubmitForReview(task.id)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 hover:bg-emerald-500/20 text-xs font-medium flex items-center gap-1.5 transition-colors"
                  >
                    <Send size={12} />
                    <span>Submit for Review</span>
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
