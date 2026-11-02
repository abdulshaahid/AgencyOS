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
  Sparkles,
  Send,
} from "lucide-react";
import { formatDate, formatTime, formatMinutesToDuration, getPriorityColor } from "@/lib/utils";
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
    <div className="space-y-8 max-w-5xl">
      {/* Welcome Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#EAEAEA] dark:border-[#303030]">
        <div>
          <div className="flex items-center gap-2 text-xs text-[#888888] mb-1">
            <span>{employee?.department?.name || "Agency Operations"}</span>
            <span>•</span>
            <span className="font-mono">{employee?.employeeId}</span>
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Welcome back, {employee?.user?.name.split(" ")[0]}!
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Here is your daily focus, attendance tracker, and active task queue.
          </p>
        </div>

        {/* Quick Attendance Widget */}
        <div className="flex items-center gap-3 bg-[#FAFAF9] dark:bg-[#1E1E1E] p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030]">
          <div className="text-left">
            <div className="text-[11px] font-medium text-[#888888] uppercase tracking-wider">
              Shift Status
            </div>
            <div className="text-xs font-semibold text-[#202020] dark:text-neutral-200">
              {isCheckedIn
                ? `Checked in at ${formatTime(attendance.checkIn)}`
                : isShiftCompleted
                ? `Completed (${formatMinutesToDuration(attendance.durationMinutes)})`
                : "Not checked in"}
            </div>
          </div>

          {!isCheckedIn && !isShiftCompleted && (
            <button
              onClick={handleCheckIn}
              disabled={attLoading}
              className="px-3 py-1.5 rounded-md bg-[#2CCB8F] hover:bg-[#24b07a] text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition-colors disabled:opacity-50"
            >
              <Play size={12} fill="currentColor" />
              <span>Check In</span>
            </button>
          )}

          {isCheckedIn && (
            <button
              onClick={handleCheckOut}
              disabled={attLoading}
              className="px-3 py-1.5 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition-colors disabled:opacity-50"
            >
              <Square size={12} fill="currentColor" />
              <span>Check Out</span>
            </button>
          )}

          {isShiftCompleted && (
            <span className="text-[11px] font-medium text-emerald-700 dark:text-emerald-400 bg-emerald-50 dark:bg-emerald-950/40 px-2 py-1 rounded">
              Shift Done ✓
            </span>
          )}
        </div>
      </div>

      {attError && (
        <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs">
          {attError}
        </div>
      )}

      {/* Focus & Hours Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] font-medium text-[#888888] uppercase">In Progress</div>
          <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1">
            {tasksInProgress.length}
          </div>
          <div className="text-[10px] text-[#888888]">Active sprint tasks</div>
        </div>

        <div className="p-3.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] font-medium text-[#888888] uppercase">Under Review</div>
          <div className="text-2xl font-bold text-purple-600 dark:text-purple-400 mt-1">
            {tasksUnderReview.length}
          </div>
          <div className="text-[10px] text-[#888888]">With your manager</div>
        </div>

        <div className="p-3.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] font-medium text-[#888888] uppercase">Today's Hours</div>
          <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
            {todayHours}h
          </div>
          <div className="text-[10px] text-[#888888]">Logged manually</div>
        </div>

        <div className="p-3.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] font-medium text-[#888888] uppercase">Week Total</div>
          <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
            {weekHours}h
          </div>
          <div className="text-[10px] text-[#888888]">Current timesheet</div>
        </div>
      </div>

      {/* Main Focus: Tasks In Progress (What to work on right now) */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
        <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Active Focus & In-Progress Tasks
            </h2>
            <p className="text-xs text-[#888888]">
              Your top priority tasks. When ready, click "Submit for Review".
            </p>
          </div>
          <Link
            href="/my-tasks"
            className="text-xs text-[#239B70] hover:underline flex items-center gap-1"
          >
            All my tasks ({tasks.length}) <ArrowRight size={12} />
          </Link>
        </div>

        {tasksInProgress.length === 0 ? (
          <div className="p-8 text-center text-xs text-[#888888]">
            No tasks currently marked "In Progress". Check your{" "}
            <Link href="/my-tasks" className="text-[#239B70] underline">
              assigned backlog
            </Link>{" "}
            to pick up work.
          </div>
        ) : (
          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {tasksInProgress.map((task: any) => (
              <div
                key={task.id}
                className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 hover:bg-black/2 dark:hover:bg-white/2 transition-colors"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono text-[#888888]">{task.taskId}</span>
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
                    <span>Due: {formatDate(task.dueDate)}</span>
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-shrink-0">
                  <Link
                    href={`/timesheets?taskId=${task.id}`}
                    className="px-2.5 py-1 text-xs border border-[#EAEAEA] dark:border-[#303030] rounded-md text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5 transition-colors flex items-center gap-1"
                  >
                    <Clock size={12} />
                    <span>Log Time</span>
                  </Link>
                  <button
                    onClick={() => handleSubmitForReview(task.id)}
                    className="px-2.5 py-1 text-xs bg-[#202020] text-white dark:bg-white dark:text-[#202020] rounded-md font-medium hover:opacity-90 transition-opacity flex items-center gap-1"
                  >
                    <Send size={12} />
                    <span>Submit for Review</span>
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Two columns: Upcoming Deadlines & Quick Work Logger Link */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Deadlines */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] p-5">
          <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 mb-3 flex items-center gap-2">
            <AlertCircle size={15} className="text-amber-500" />
            <span>Upcoming Deadlines</span>
          </h2>
          <div className="space-y-2.5">
            {upcomingDeadlines.length === 0 ? (
              <p className="text-xs text-[#888888]">No imminent deadlines.</p>
            ) : (
              upcomingDeadlines.map((t: any) => (
                <div key={t.id} className="text-xs flex items-center justify-between py-1 border-b border-[#EAEAEA]/60 dark:border-[#303030]/60 last:border-0">
                  <span className="font-medium text-neutral-800 dark:text-neutral-200 truncate max-w-[240px]">
                    {t.title}
                  </span>
                  <span className="text-[11px] font-mono text-[#888888]">
                    {formatDate(t.dueDate)}
                  </span>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Quick Operations Actions */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E] p-5 flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Time & Attendance Operations
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Remember to manually log all task durations before end of day.
            </p>
          </div>

          <div className="space-y-2">
            <Link
              href="/timesheets"
              className="w-full flex items-center justify-between p-2.5 rounded-lg bg-white dark:bg-[#252525] border border-[#EAEAEA] dark:border-[#303030] text-xs font-medium text-neutral-800 dark:text-neutral-200 hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all"
            >
              <div className="flex items-center gap-2">
                <Clock size={14} className="text-[#2CCB8F]" />
                <span>Open Work Log & Weekly Timesheet</span>
              </div>
              <ArrowRight size={13} className="text-[#888888]" />
            </Link>

            <Link
              href="/attendance"
              className="w-full flex items-center justify-between p-2.5 rounded-lg bg-white dark:bg-[#252525] border border-[#EAEAEA] dark:border-[#303030] text-xs font-medium text-neutral-800 dark:text-neutral-200 hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all"
            >
              <div className="flex items-center gap-2">
                <CalendarCheck2 size={14} className="text-[#5389C9]" />
                <span>Submit Leave Request or Correction</span>
              </div>
              <ArrowRight size={13} className="text-[#888888]" />
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
}

