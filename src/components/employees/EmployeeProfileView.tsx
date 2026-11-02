"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Mail,
  Phone,
  Building2,
  Calendar,
  Clock,
  CheckCircle2,
  ListTodo,
  FileText,
  CalendarCheck2,
  Shield,
  Layers,
} from "lucide-react";
import { formatDate, formatTime, formatHours, formatMinutesToDuration, getPriorityColor, getStatusColor } from "@/lib/utils";

interface EmployeeProfileViewProps {
  employee: any;
}

export function EmployeeProfileView({ employee }: EmployeeProfileViewProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "tasks" | "worklogs" | "timesheets" | "attendance">("overview");

  // Calculations
  let totalLoggedMinutes = 0;
  for (const log of employee.workLogs) {
    totalLoggedMinutes += log.hours * 60 + log.minutes;
  }

  const assignedTasks = employee.taskAssignments.map((a: any) => a.task);
  const activeTasks = assignedTasks.filter((t: any) => t.status === "IN_PROGRESS" || t.status === "UNDER_REVIEW");
  const completedTasks = assignedTasks.filter((t: any) => t.status === "COMPLETED");

  const presentDays = employee.attendances.filter((a: any) => a.status === "PRESENT").length;
  const lateDays = employee.attendances.filter((a: any) => a.status === "LATE").length;

  return (
    <div className="space-y-6">
      {/* Back button */}
      <div>
        <Link
          href="/employees"
          className="inline-flex items-center gap-1.5 text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white transition-colors"
        >
          <ArrowLeft size={13} />
          <span>Back to Employee Directory</span>
        </Link>
      </div>

      {/* Header Profile Card */}
      <div className="p-6 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-xl overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xl flex-shrink-0">
            {employee.user.avatar ? (
              <img src={employee.user.avatar} alt={employee.user.name} className="w-full h-full object-cover" />
            ) : (
              employee.user.name.charAt(0)
            )}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
                {employee.user.name}
              </h1>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 font-semibold">
                {employee.user.role}
              </span>
            </div>
            <div className="text-xs text-[#888888] mt-0.5 flex flex-wrap items-center gap-2.5">
              <span>{employee.designation}</span>
              <span>•</span>
              <span className="font-mono text-[11px]">{employee.employeeId}</span>
              <span>•</span>
              <span>{employee.department?.name || "General Operations"}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-[#888888] pt-4 md:pt-0 border-t md:border-t-0 border-[#EAEAEA] dark:border-[#303030]">
          <div className="flex items-center gap-1.5">
            <Mail size={13} />
            <span>{employee.user.email}</span>
          </div>
          {employee.phone && (
            <div className="flex items-center gap-1.5">
              <Phone size={13} />
              <span>{employee.phone}</span>
            </div>
          )}
          <div className="flex items-center gap-1.5">
            <Calendar size={13} />
            <span>Joined {formatDate(employee.joiningDate)}</span>
          </div>
        </div>
      </div>

      {/* Profile Navigation Tabs */}
      <div className="flex items-center gap-1 border-b border-[#EAEAEA] dark:border-[#303030] pb-px text-xs font-medium">
        {[
          { key: "overview", label: "Overview", count: null },
          { key: "tasks", label: "Assigned Tasks", count: assignedTasks.length },
          { key: "worklogs", label: "Work Logs", count: employee.workLogs.length },
          { key: "timesheets", label: "Timesheets", count: employee.timesheets.length },
          { key: "attendance", label: "Attendance History", count: employee.attendances.length },
        ].map((tab) => (
          <button
            key={tab.key}
            onClick={() => setActiveTab(tab.key as any)}
            className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
              activeTab === tab.key
                ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
                : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            <span>{tab.label}</span>
            {tab.count !== null && (
              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-black/5 dark:bg-white/10">
                {tab.count}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab 1: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Active Tasks</div>
              <div className="text-2xl font-bold text-blue-600 dark:text-blue-400 mt-1">
                {activeTasks.length}
              </div>
              <div className="text-[10px] text-[#888888]">In progress or review</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Completed Tasks</div>
              <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
                {completedTasks.length}
              </div>
              <div className="text-[10px] text-[#888888]">Fully verified</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Total Logged Time</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
                {Math.round((totalLoggedMinutes / 60) * 10) / 10}h
              </div>
              <div className="text-[10px] text-[#888888]">Across all projects</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Attendance Record</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1">
                {presentDays} / {employee.attendances.length}
              </div>
              <div className="text-[10px] text-[#888888]">{lateDays} late check-ins</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-3">
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Staff Information
              </h2>
              <div className="text-xs divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                <div className="py-2 flex justify-between">
                  <span className="text-[#888888]">Employment Status:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {employee.employmentStatus.replace("_", " ")}
                  </span>
                </div>
                <div className="py-2 flex justify-between">
                  <span className="text-[#888888]">Reporting Manager:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {employee.reportingManager?.user?.name || "Direct to Founder"}
                  </span>
                </div>
                <div className="py-2 flex justify-between">
                  <span className="text-[#888888]">Hourly Billing Rate:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200 font-mono">
                    ${employee.hourlyRate}/hr
                  </span>
                </div>
                <div className="py-2 flex justify-between">
                  <span className="text-[#888888]">Joining Date:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {formatDate(employee.joiningDate)}
                  </span>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-3">
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Recent Work Activity
              </h2>
              <div className="space-y-2">
                {employee.workLogs.slice(0, 4).map((log: any) => (
                  <div key={log.id} className="text-xs p-2 rounded bg-[#FAFAF9] dark:bg-[#252525] border border-[#EAEAEA]/60 dark:border-[#303030]/60">
                    <div className="flex justify-between items-center mb-1">
                      <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                        {log.task?.title}
                      </span>
                      <span className="font-mono text-[#2CCB8F] font-bold">
                        {formatHours(log.hours, log.minutes)}
                      </span>
                    </div>
                    <p className="text-[11px] text-[#666666] dark:text-[#999999] line-clamp-1">
                      {log.description}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Assigned Tasks */}
      {activeTab === "tasks" && (
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Task ID</th>
                <th className="py-2.5 px-3 font-medium">Title</th>
                <th className="py-2.5 px-3 font-medium">Project</th>
                <th className="py-2.5 px-3 font-medium">Priority</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {assignedTasks.map((t: any) => (
                <tr key={t.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-mono text-[#888888]">{t.taskId}</td>
                  <td className="py-3 px-3 font-medium text-neutral-800 dark:text-neutral-200">{t.title}</td>
                  <td className="py-3 px-3 text-[#888888]">{t.project?.name}</td>
                  <td className="py-3 px-3">
                    <span className={`text-[9px] px-1.5 py-0.2 rounded border font-medium ${getPriorityColor(t.priority)}`}>
                      {t.priority}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span className={`text-[9px] px-1.5 py-0.2 rounded border font-semibold ${getStatusColor(t.status)}`}>
                      {t.status.replace("_", " ")}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right text-[#888888] font-mono">{formatDate(t.dueDate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Work Logs */}
      {activeTab === "worklogs" && (
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Date</th>
                <th className="py-2.5 px-3 font-medium">Task</th>
                <th className="py-2.5 px-3 font-medium">Description</th>
                <th className="py-2.5 px-4 font-medium text-right">Duration</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {employee.workLogs.map((log: any) => (
                <tr key={log.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 text-[#888888]">{formatDate(log.workDate)}</td>
                  <td className="py-3 px-3 font-medium text-neutral-800 dark:text-neutral-200">{log.task?.title}</td>
                  <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">{log.description}</td>
                  <td className="py-3 px-4 text-right font-mono font-semibold text-[#2CCB8F]">{formatHours(log.hours, log.minutes)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 4: Timesheets */}
      {activeTab === "timesheets" && (
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Week Period</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-3 font-medium">Submitted</th>
                <th className="py-2.5 px-3 font-medium">Reviewed By</th>
                <th className="py-2.5 px-4 font-medium text-right">Manager Comment</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {employee.timesheets.map((ts: any) => (
                <tr key={ts.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-medium text-neutral-800 dark:text-neutral-200">
                    {formatDate(ts.weekStartDate)} - {formatDate(ts.weekEndDate)}
                  </td>
                  <td className="py-3 px-3">
                    <span className={`text-[9px] px-1.5 py-0.5 rounded font-semibold ${getStatusColor(ts.status)}`}>
                      {ts.status}
                    </span>
                  </td>
                  <td className="py-3 px-3 text-[#888888]">{formatDate(ts.submittedAt)}</td>
                  <td className="py-3 px-3 text-[#888888]">{ts.reviewedBy?.name || "—"}</td>
                  <td className="py-3 px-4 text-right text-[#888888] italic">{ts.managerComment || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 5: Attendance */}
      {activeTab === "attendance" && (
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Date</th>
                <th className="py-2.5 px-3 font-medium">Check-In</th>
                <th className="py-2.5 px-3 font-medium">Check-Out</th>
                <th className="py-2.5 px-3 font-medium">Duration</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {employee.attendances.map((att: any) => (
                <tr key={att.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-medium text-neutral-800 dark:text-neutral-200">{formatDate(att.date)}</td>
                  <td className="py-3 px-3 font-mono text-[#888888]">{formatTime(att.checkIn)}</td>
                  <td className="py-3 px-3 font-mono text-[#888888]">{formatTime(att.checkOut)}</td>
                  <td className="py-3 px-3 font-mono text-[#2CCB8F]">{formatMinutesToDuration(att.durationMinutes)}</td>
                  <td className="py-3 px-3">
                    <span className={`text-[9px] px-1.5 py-0.5 rounded font-semibold ${getStatusColor(att.status)}`}>
                      {att.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right text-[#888888]">{att.notes || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
