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
  X,
} from "lucide-react";
import { formatDate } from "@/lib/utils";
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

  const handleReviewTimesheet = async (timesheetId: string, status: "APPROVED" | "REJECTED") => {
    const comments = prompt(
      status === "APPROVED" ? "Approval notes (optional):" : "Reason for timesheet rejection:"
    );
    if (status === "REJECTED" && !comments) return;

    setReviewLoadingId(timesheetId);
    const res = await reviewTimesheetAction(timesheetId, status, comments || undefined);
    if ((res as any)?.error) {
      alert((res as any).error);
    } else {
      window.location.reload();
    }
    setReviewLoadingId(null);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Timesheets & Work Logs
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Manual work-hour logging, weekly submissions, and managerial review workflows.
          </p>
        </div>

        <button
          onClick={() => setShowLogModal(true)}
          className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-white text-zinc-950 text-xs font-medium hover:bg-zinc-200 transition-colors"
        >
          <Plus size={14} />
          <span>Log Work Hours</span>
        </button>
      </div>

      {/* Current Week Timesheet Banner Card */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-5">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs text-zinc-400 font-medium">Active Weekly Period:</span>
              <span className="text-xs font-mono font-medium text-white">
                {currentTimesheet
                  ? `${formatDate(currentTimesheet.startDate)} — ${formatDate(currentTimesheet.endDate)}`
                  : "Current Week"}
              </span>
            </div>
            <div className="flex items-center gap-3">
              <span className="text-3xl font-bold font-mono tracking-tight text-white">
                {currentTotalHours}h
              </span>
              <span className="text-xs text-zinc-500 font-mono">logged this week</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`text-[10px] font-mono uppercase px-2.5 py-1 rounded-md font-medium ${
                currentTimesheet?.status === TimesheetStatus.APPROVED
                  ? "bg-emerald-500/10 text-emerald-400"
                  : currentTimesheet?.status === TimesheetStatus.SUBMITTED
                  ? "bg-purple-500/10 text-purple-400"
                  : currentTimesheet?.status === TimesheetStatus.REJECTED
                  ? "bg-rose-500/10 text-rose-400"
                  : "bg-white/[0.06] text-zinc-300"
              }`}
            >
              Status: {currentTimesheet?.status || "DRAFT"}
            </span>

            {currentTimesheet?.status === TimesheetStatus.DRAFT && (
              <button
                onClick={handleSubmitWeeklyTimesheet}
                className="px-3.5 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 text-xs font-medium flex items-center gap-1.5 transition-colors"
              >
                <Send size={12} />
                <span>Submit Weekly Timesheet</span>
              </button>
            )}
          </div>
        </div>

        {/* Work logs table inside current timesheet */}
        <div className="rounded-xl bg-[#111113] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#0c0c0e] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-2.5 px-3 font-normal">Date</th>
                <th className="py-2.5 px-3 font-normal">Task & Project</th>
                <th className="py-2.5 px-3 font-normal">Notes</th>
                <th className="py-2.5 px-4 font-normal text-right">Logged Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {currentTimesheet?.workLogs?.length === 0 ? (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-zinc-500 text-xs">
                    No work hours logged yet for this week. Click "Log Work Hours" above.
                  </td>
                </tr>
              ) : (
                currentTimesheet?.workLogs?.map((log: any) => (
                  <tr key={log.id} className="hover:bg-white/[0.02]">
                    <td className="py-2.5 px-3 font-mono text-zinc-400">
                      {formatDate(log.workDate)}
                    </td>
                    <td className="py-2.5 px-3">
                      <div className="font-medium text-white">{log.task?.title}</div>
                      <div className="text-[11px] text-zinc-500">
                        {log.task?.project?.client?.name} • {log.task?.project?.name}
                      </div>
                    </td>
                    <td className="py-2.5 px-3 text-zinc-400">
                      {log.description || "Implementation & deliverable execution"}
                    </td>
                    <td className="py-2.5 px-4 text-right font-mono font-medium text-emerald-400">
                      {log.hours}h {log.minutes > 0 ? `${log.minutes}m` : ""}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Manager Timesheet Review Queue (Image 4 table style) */}
      {(isAdmin || isManager) && (
        <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-white">
                Team Timesheets Review
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Review submitted weekly timesheets from your reporting engineers and designers.
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
                <tr>
                  <th className="py-3 px-3 font-normal">Employee</th>
                  <th className="py-3 px-3 font-normal">Period</th>
                  <th className="py-3 px-3 font-normal font-mono text-center">Total Hours</th>
                  <th className="py-3 px-3 font-normal">Status</th>
                  <th className="py-3 px-4 font-normal text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.03]">
                {allTimesheets.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="py-8 text-center text-zinc-500">
                      No timesheets found
                    </td>
                  </tr>
                ) : (
                  allTimesheets.map((ts) => {
                    let totalMin = 0;
                    for (const l of ts.workLogs || []) totalMin += l.hours * 60 + l.minutes;
                    const hoursDec = Math.round((totalMin / 60) * 10) / 10;
                    const isExpanded = inspectingTsId === ts.id;

                    return (
                      <React.Fragment key={ts.id}>
                        <tr className="hover:bg-white/[0.02] transition-colors">
                          <td className="py-3 px-3">
                            <div className="flex items-center gap-2">
                              <span className="font-medium text-white">{ts.employee?.user?.name}</span>
                              <span className="font-mono text-[10px] text-zinc-500">({ts.employee?.employeeId})</span>
                            </div>
                          </td>
                          <td className="py-3 px-3 font-mono text-zinc-400">
                            {formatDate(ts.startDate)} — {formatDate(ts.endDate)}
                          </td>
                          <td className="py-3 px-3 font-mono text-center font-medium text-emerald-400">
                            {hoursDec}h
                          </td>
                          <td className="py-3 px-3">
                            <span
                              className={`text-[10px] uppercase font-mono px-2 py-0.5 rounded font-medium ${
                                ts.status === "APPROVED"
                                  ? "bg-emerald-500/10 text-emerald-400"
                                  : ts.status === "SUBMITTED"
                                  ? "bg-purple-500/10 text-purple-400"
                                  : ts.status === "REJECTED"
                                  ? "bg-rose-500/10 text-rose-400"
                                  : "bg-white/[0.06] text-zinc-400"
                              }`}
                            >
                              {ts.status}
                            </span>
                          </td>
                          <td className="py-3 px-4 text-right">
                            <div className="flex items-center justify-end gap-2">
                              <button
                                onClick={() => setInspectingTsId(isExpanded ? null : ts.id)}
                                className="px-2 py-1 rounded-md bg-[#1a1a1e] hover:bg-[#222226] text-zinc-300 text-[11px]"
                              >
                                {isExpanded ? "Hide" : "Inspect Logs"}
                              </button>

                              {ts.status === "SUBMITTED" && (
                                <>
                                  <button
                                    disabled={reviewLoadingId === ts.id}
                                    onClick={() => handleReviewTimesheet(ts.id, "APPROVED")}
                                    className="px-2.5 py-1 rounded-md bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-medium text-[11px] disabled:opacity-50"
                                  >
                                    Approve
                                  </button>
                                  <button
                                    disabled={reviewLoadingId === ts.id}
                                    onClick={() => handleReviewTimesheet(ts.id, "REJECTED")}
                                    className="px-2.5 py-1 rounded-md bg-rose-500/10 border border-rose-500/20 text-rose-400 hover:bg-rose-500/20 font-medium text-[11px] disabled:opacity-50"
                                  >
                                    Reject
                                  </button>
                                </>
                              )}
                            </div>
                          </td>
                        </tr>

                        {/* Collapsible Log details row */}
                        {isExpanded && (
                          <tr className="bg-[#0c0c0e]">
                            <td colSpan={5} className="p-4">
                              <div className="text-xs font-semibold text-zinc-400 mb-2">
                                Timesheet Work Logs ({ts.workLogs?.length || 0})
                              </div>
                              <div className="space-y-1.5">
                                {ts.workLogs?.map((l: any) => (
                                  <div
                                    key={l.id}
                                    className="p-2 rounded-lg bg-[#141416] border border-white/[0.04] flex items-center justify-between text-xs"
                                  >
                                    <div>
                                      <span className="font-mono text-zinc-500 mr-2">{formatDate(l.workDate)}</span>
                                      <span className="font-medium text-white">{l.task?.title}</span>
                                      <span className="text-zinc-500 text-[11px] ml-2">({l.task?.project?.name})</span>
                                    </div>
                                    <span className="font-mono text-emerald-400 font-medium">
                                      {l.hours}h {l.minutes > 0 ? `${l.minutes}m` : ""}
                                    </span>
                                  </div>
                                ))}
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Log Work Modal */}
      {showLogModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#141416] rounded-2xl border border-white/[0.08] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Log Working Hours
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Record actual hours against an assigned client deliverable.
                </p>
              </div>
              <button
                onClick={() => setShowLogModal(false)}
                className="p-1 rounded-md text-zinc-500 hover:text-white hover:bg-white/[0.06]"
              >
                <X size={16} />
              </button>
            </div>

            {logError && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400 mb-4">
                {logError}
              </div>
            )}

            <form onSubmit={handleLogSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Assigned Task *
                </label>
                <select
                  required
                  value={selectedTaskId}
                  onChange={(e) => setSelectedTaskId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                >
                  {assignedTasks.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.taskId} — {t.title} ({t.project?.name})
                    </option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Date Worked *
                  </label>
                  <input
                    type="date"
                    required
                    value={workDate}
                    onChange={(e) => setWorkDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Hours *
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="24"
                    required
                    value={hours}
                    onChange={(e) => setHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Minutes
                  </label>
                  <input
                    type="number"
                    min="0"
                    max="59"
                    step="5"
                    value={minutes}
                    onChange={(e) => setMinutes(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Work Summary / Deliverable Notes
                </label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Implemented frontend components and responsive layout according to design specs..."
                  className="w-full p-3 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-white/20 text-xs"
                />
              </div>

              <div className="pt-4 flex items-center justify-end gap-2 border-t border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setShowLogModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={logLoading}
                  className="px-4 py-1.5 rounded-lg bg-white text-zinc-950 font-medium hover:bg-zinc-200 transition-colors disabled:opacity-50"
                >
                  {logLoading ? "Recording..." : "Save Work Log"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
