"use client";

import React, { useState } from "react";
import {
  Clock,
  Plus,
  Send,
  Check,
  RotateCcw,
  AlertCircle,
  FileText,
  Calendar,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import { formatDate, formatHours, getStatusColor } from "@/lib/utils";
import {
  logWorkHoursAction,
  submitTimesheetAction,
  reviewTimesheetAction,
} from "@/lib/timesheets/actions";
import { TimesheetStatus, Role } from "@prisma/client";

interface TimesheetsViewProps {
  currentTimesheet: any;
  allTimesheets: any[];
  assignedTasks: any[];
  currentUser: {
    id: string;
    role: Role;
    name: string;
  };
}

export function TimesheetsView({
  currentTimesheet,
  allTimesheets,
  assignedTasks,
  currentUser,
}: TimesheetsViewProps) {
  const [showLogModal, setShowLogModal] = useState(false);
  const [selectedTaskId, setSelectedTaskId] = useState(assignedTasks[0]?.id || "");
  const [workDate, setWorkDate] = useState(new Date().toISOString().split("T")[0]);
  const [hours, setHours] = useState("2");
  const [minutes, setMinutes] = useState("30");
  const [description, setDescription] = useState("");
  const [logLoading, setLogLoading] = useState(false);
  const [logError, setLogError] = useState<string | null>(null);

  // Expanded inspection state for managers
  const [inspectingTsId, setInspectingTsId] = useState<string | null>(null);
  const [reviewLoadingId, setReviewLoadingId] = useState<string | null>(null);

  const isAdmin = currentUser.role === Role.ADMIN;
  const isManager = currentUser.role === Role.MANAGER;

  // Calculate current timesheet totals
  let totalCurrentMinutes = 0;
  for (const log of currentTimesheet?.workLogs || []) {
    totalCurrentMinutes += log.hours * 60 + log.minutes;
  }
  const currentTotalHours = Math.round((totalCurrentMinutes / 60) * 10) / 10;

  const handleLogSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLogLoading(true);
    setLogError(null);

    const formData = new FormData();
    formData.append("taskId", selectedTaskId);
    formData.append("workDate", workDate);
    formData.append("hours", hours);
    formData.append("minutes", minutes);
    formData.append("description", description);

    const res = await logWorkHoursAction(formData);
    if (res?.error) {
      setLogError(res.error);
      setLogLoading(false);
    } else {
      setShowLogModal(false);
      setDescription("");
      setLogLoading(false);
      window.location.reload();
    }
  };

  const handleSubmitWeeklyTimesheet = async () => {
    if (!currentTimesheet) return;
    if (confirm("Are you sure you want to submit this weekly timesheet to your manager for review?")) {
      const res = await submitTimesheetAction(currentTimesheet.id);
      if (res?.error) {
        alert(res.error);
      } else {
        window.location.reload();
      }
    }
  };

  const handleReviewTimesheet = async (
    timesheetId: string,
    status: TimesheetStatus
  ) => {
    const comment = prompt(
      status === TimesheetStatus.APPROVED
        ? "Add optional approval comments:"
        : "Enter reason for timesheet revision / rejection:",
      status === TimesheetStatus.APPROVED ? "Hours approved." : "Please correct hours logged on Wednesday."
    );

    if (comment === null) return;
    setReviewLoadingId(timesheetId);
    await reviewTimesheetAction(timesheetId, status, comment);
    setReviewLoadingId(null);
    window.location.reload();
  };

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Work Logs & Timesheet Management
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Manual time tracking against authorized task deliverables and weekly submission approvals.
          </p>
        </div>

        <button
          onClick={() => setShowLogModal(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
        >
          <Clock size={14} />
          <span>Log Work Hours</span>
        </button>
      </div>

      {/* Current Weekly Timesheet Card (For Employee or Self) */}
      {currentTimesheet && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#EAEAEA] dark:border-[#303030]">
            <div>
              <div className="text-[11px] uppercase tracking-wider text-[#888888] font-medium">
                Current Week Period
              </div>
              <h2 className="text-lg font-bold text-[#202020] dark:text-neutral-100">
                {formatDate(currentTimesheet.weekStartDate)} — {formatDate(currentTimesheet.weekEndDate)}
              </h2>
            </div>

            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-[11px] text-[#888888]">Week Total</div>
                <div className="text-xl font-bold font-mono text-[#2CCB8F]">
                  {currentTotalHours} hrs
                </div>
              </div>

              <span
                className={`text-[10px] uppercase font-mono px-2.5 py-1 rounded border font-semibold ${getStatusColor(
                  currentTimesheet.status
                )}`}
              >
                {currentTimesheet.status}
              </span>

              {currentTimesheet.status !== "APPROVED" && currentTimesheet.status !== "SUBMITTED" && (
                <button
                  onClick={handleSubmitWeeklyTimesheet}
                  className="px-3.5 py-1.5 rounded-lg bg-[#2CCB8F] hover:bg-[#24b07a] text-white text-xs font-medium flex items-center gap-1.5 shadow-xs transition-colors"
                >
                  <Send size={13} />
                  <span>Submit Timesheet</span>
                </button>
              )}
            </div>
          </div>

          {/* Daily Work Logs for current week */}
          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#888888] mb-3">
              Work Logs in This Timesheet ({currentTimesheet.workLogs?.length || 0})
            </h3>

            {currentTimesheet.workLogs?.length === 0 ? (
              <div className="p-8 text-center text-xs text-[#888888] bg-[#FAFAF9] dark:bg-[#181818] rounded-lg border border-dashed border-[#EAEAEA] dark:border-[#303030]">
                No hours logged yet for this week. Click "Log Work Hours" to record time.
              </div>
            ) : (
              <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] overflow-hidden">
                <table className="w-full text-xs text-left">
                  <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
                    <tr>
                      <th className="py-2.5 px-4 font-medium">Date</th>
                      <th className="py-2.5 px-3 font-medium">Task</th>
                      <th className="py-2.5 px-3 font-medium">Project / Client</th>
                      <th className="py-2.5 px-3 font-medium">Activity Description</th>
                      <th className="py-2.5 px-4 font-medium text-right font-mono">Duration</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                    {currentTimesheet.workLogs?.map((log: any) => (
                      <tr key={log.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                        <td className="py-3 px-4 font-mono text-[#888888]">
                          {formatDate(log.workDate, "EEE, MMM d")}
                        </td>
                        <td className="py-3 px-3 font-semibold text-neutral-800 dark:text-neutral-200">
                          {log.task?.title}
                        </td>
                        <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">
                          {log.task?.project?.name} ({log.task?.project?.client?.name})
                        </td>
                        <td className="py-3 px-3 text-neutral-700 dark:text-neutral-300">
                          {log.description}
                        </td>
                        <td className="py-3 px-4 text-right font-mono font-bold text-[#2CCB8F]">
                          {formatHours(log.hours, log.minutes)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Manager / Admin Review Queue */}
      {(isAdmin || isManager) && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-6 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Team Timesheets Review Queue
              </h2>
              <p className="text-xs text-[#888888]">
                Review submitted hours before client invoicing and payroll protection.
              </p>
            </div>
            <span className="text-xs font-mono font-medium text-blue-700 bg-blue-50 dark:bg-blue-950/40 dark:text-blue-300 px-2.5 py-0.5 rounded-full">
              {allTimesheets.filter((t) => t.status === "SUBMITTED").length} pending review
            </span>
          </div>

          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {allTimesheets.map((ts) => {
              let totalMins = 0;
              for (const l of ts.workLogs) {
                totalMins += l.hours * 60 + l.minutes;
              }
              const hoursVal = Math.round((totalMins / 60) * 10) / 10;
              const isExpanded = inspectingTsId === ts.id;

              return (
                <div key={ts.id} className="p-4 space-y-3">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="w-8 h-8 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xs flex-shrink-0">
                        {ts.employee?.user?.avatar ? (
                          <img
                            src={ts.employee.user.avatar}
                            alt={ts.employee.user.name}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          ts.employee?.user?.name?.charAt(0)
                        )}
                      </div>
                      <div>
                        <div className="font-semibold text-xs text-neutral-800 dark:text-neutral-100">
                          {ts.employee?.user?.name}
                        </div>
                        <div className="text-[11px] text-[#888888]">
                          {ts.employee?.department?.name || "Operations"} • {formatDate(ts.weekStartDate)} - {formatDate(ts.weekEndDate)}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <span className="font-mono text-xs font-bold text-[#2CCB8F]">
                        {hoursVal} hrs
                      </span>

                      <span
                        className={`text-[9px] uppercase font-mono px-2 py-0.5 rounded border font-semibold ${getStatusColor(
                          ts.status
                        )}`}
                      >
                        {ts.status}
                      </span>

                      {/* Approval Actions for Managers */}
                      {ts.status === "SUBMITTED" && (
                        <div className="flex items-center gap-1.5">
                          <button
                            disabled={reviewLoadingId === ts.id}
                            onClick={() => handleReviewTimesheet(ts.id, TimesheetStatus.APPROVED)}
                            className="px-2.5 py-1 text-xs bg-emerald-600 hover:bg-emerald-700 text-white rounded-md font-medium transition-colors"
                          >
                            Approve
                          </button>
                          <button
                            disabled={reviewLoadingId === ts.id}
                            onClick={() => handleReviewTimesheet(ts.id, TimesheetStatus.REVISION_REQUIRED)}
                            className="px-2.5 py-1 text-xs border border-amber-300 text-amber-700 hover:bg-amber-50 rounded-md font-medium transition-colors"
                          >
                            Revise
                          </button>
                        </div>
                      )}

                      <button
                        onClick={() => setInspectingTsId(isExpanded ? null : ts.id)}
                        className="p-1 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white"
                        title="Toggle work logs inspection"
                      >
                        {isExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                      </button>
                    </div>
                  </div>

                  {/* Expanded Work Logs View */}
                  {isExpanded && (
                    <div className="bg-[#FAFAF9] dark:bg-[#181818] rounded-lg p-3 border border-[#EAEAEA] dark:border-[#303030] space-y-2 text-xs">
                      <div className="font-semibold text-[11px] text-[#888888] uppercase">
                        Work Log Entries Breakdown
                      </div>
                      <div className="divide-y divide-[#EAEAEA]/60 dark:divide-[#303030]/60">
                        {ts.workLogs.map((log: any) => (
                          <div key={log.id} className="py-2 flex items-center justify-between text-xs">
                            <div>
                              <div className="font-medium text-neutral-800 dark:text-neutral-200">
                                {log.task?.title} ({log.task?.project?.client?.name})
                              </div>
                              <div className="text-[11px] text-[#888888]">{log.description}</div>
                            </div>
                            <div className="text-right">
                              <span className="font-mono font-bold text-[#2CCB8F]">
                                {formatHours(log.hours, log.minutes)}
                              </span>
                              <div className="text-[10px] text-[#888888] font-mono">
                                {formatDate(log.workDate)}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Log Work Hours Modal */}
      {showLogModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-md bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 text-xs">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Log Working Hours
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Manually record the hours dedicated to your assigned task.
            </p>

            {logError && (
              <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs mb-3">
                {logError}
              </div>
            )}

            <form onSubmit={handleLogSubmit} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Assigned Task *
                </label>
                <select
                  required
                  value={selectedTaskId}
                  onChange={(e) => setSelectedTaskId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                >
                  {assignedTasks.map((t) => (
                    <option key={t.id} value={t.id}>
                      [{t.taskId}] {t.title} ({t.project?.client?.name})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Work Date *
                </label>
                <input
                  type="date"
                  required
                  value={workDate}
                  onChange={(e) => setWorkDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Hours
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="24"
                    value={hours}
                    onChange={(e) => setHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none font-mono"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Minutes
                  </label>
                  <select
                    value={minutes}
                    onChange={(e) => setMinutes(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none font-mono"
                  >
                    <option value="0">0 mins</option>
                    <option value="15">15 mins</option>
                    <option value="30">30 mins</option>
                    <option value="45">45 mins</option>
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Activity Description *
                </label>
                <textarea
                  rows={3}
                  required
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="e.g. Designed promotional post variations and completed the requested revisions."
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowLogModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={logLoading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] text-white dark:bg-white dark:text-[#202020] font-medium hover:opacity-90 disabled:opacity-50"
                >
                  {logLoading ? "Saving..." : "Record Time"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
