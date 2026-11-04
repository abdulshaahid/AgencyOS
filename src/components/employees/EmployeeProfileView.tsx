"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Mail,
  Phone,
  Calendar,
  Clock,
  CheckCircle2,
  ListTodo,
  FileText,
  CalendarCheck2,
  Users,
} from "lucide-react";
import { formatDate, formatTime, formatMinutesToDuration } from "@/lib/utils";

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
          className="inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-white transition-colors"
        >
          <ArrowLeft size={13} />
          <span>Back to User Management</span>
        </Link>
      </div>

      {/* Header Profile Card (Image 4 / Image 3 inspired) */}
      <div className="p-6 rounded-2xl bg-[#141416] border border-white/[0.04] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl overflow-hidden bg-zinc-800 border border-white/[0.08] flex items-center justify-center font-bold text-xl text-white flex-shrink-0">
            {employee.user.avatar ? (
              <img src={employee.user.avatar} alt={employee.user.name} className="w-full h-full object-cover" />
            ) : (
              employee.user.name.charAt(0)
            )}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-white">
                {employee.user.name}
              </h1>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-emerald-400 font-medium">
                {employee.user.role}
              </span>
            </div>
            <div className="text-xs text-zinc-400 mt-1 flex flex-wrap items-center gap-2.5">
              <span>{employee.designation}</span>
              <span>•</span>
              <span className="font-mono text-zinc-500">{employee.employeeId}</span>
              <span>•</span>
              <span>{employee.department?.name || "General Operations"}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-400 pt-4 md:pt-0 border-t md:border-t-0 border-white/[0.04]">
          <div className="flex items-center gap-1.5 font-mono">
            <Mail size={13} className="text-zinc-500" />
            <span>{employee.user.email}</span>
          </div>
          {employee.phone && (
            <div className="flex items-center gap-1.5 font-mono">
              <Phone size={13} className="text-zinc-500" />
              <span>{employee.phone}</span>
            </div>
          )}
          <div className="flex items-center gap-1.5">
            <Calendar size={13} className="text-zinc-500" />
            <span>Joined {formatDate(employee.joiningDate)}</span>
          </div>
        </div>
      </div>

      {/* Profile Navigation Tabs (Image 4 pill style) */}
      <div className="flex items-center gap-1 p-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs w-fit">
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
            className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
              activeTab === tab.key
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-white"
            }`}
          >
            <span>{tab.label}</span>
            {tab.count !== null && (
              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-white/[0.06] text-zinc-400 font-medium">
                {tab.count}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* Tab 1: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Active Tasks</div>
              <div className="text-2xl font-bold font-mono text-blue-400 mt-1">
                {activeTasks.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">In progress or review</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Completed Tasks</div>
              <div className="text-2xl font-bold font-mono text-emerald-400 mt-1">
                {completedTasks.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">Fully approved</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Total Logged Time</div>
              <div className="text-2xl font-bold text-white mt-1 font-mono">
                {Math.round((totalLoggedMinutes / 60) * 10) / 10}h
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">Across all deliverables</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Attendance Record</div>
              <div className="text-2xl font-bold text-white mt-1 font-mono">
                {presentDays} / {employee.attendances.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">{lateDays} late check-ins</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-3">
              <h2 className="text-sm font-semibold text-white">
                Staff Information
              </h2>
              <div className="text-xs divide-y divide-white/[0.04]">
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Employment Status:</span>
                  <span className="font-medium text-zinc-200">
                    {employee.employmentStatus.replace("_", " ")}
                  </span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Reporting Manager:</span>
                  <span className="font-medium text-zinc-200">
                    {employee.reportingManager?.user?.name || "Direct to Founder"}
                  </span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Hourly Rate:</span>
                  <span className="font-medium text-zinc-200 font-mono">
                    ${employee.hourlyRate}/hr
                  </span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Joining Date:</span>
                  <span className="font-medium text-zinc-200">
                    {formatDate(employee.joiningDate)}
                  </span>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-3">
              <h2 className="text-sm font-semibold text-white">
                Department & Team
              </h2>
              <div className="text-xs divide-y divide-white/[0.04]">
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Department:</span>
                  <span className="font-medium text-zinc-200">
                    {employee.department?.name || "General"}
                  </span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Department Head:</span>
                  <span className="font-medium text-zinc-200">
                    {employee.department?.head?.user?.name || "Sarah Chen"}
                  </span>
                </div>
                <div className="py-2.5 flex justify-between">
                  <span className="text-zinc-500">Active Workspaces:</span>
                  <span className="font-medium text-zinc-200 font-mono">
                    {employee.taskAssignments?.length || 0} tasks assigned
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Assigned Tasks */}
      {activeTab === "tasks" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Task ID & Title</th>
                <th className="py-3 px-3 font-normal">Project & Client</th>
                <th className="py-3 px-3 font-normal">Priority</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-4 font-normal text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {assignedTasks.map((t: any) => (
                <tr key={t.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4">
                    <span className="font-mono text-zinc-500 mr-2">{t.taskId}</span>
                    <span className="font-medium text-white">{t.title}</span>
                  </td>
                  <td className="py-3 px-3 text-zinc-400">
                    {t.project?.client?.name} • {t.project?.name}
                  </td>
                  <td className="py-3 px-3">
                    <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-white/[0.06] text-zinc-300">
                      {t.priority}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span className="text-zinc-300 text-[11px]">
                      {t.status.replace("_", " ")}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-zinc-400">
                    {formatDate(t.dueDate)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Work Logs */}
      {activeTab === "worklogs" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Date</th>
                <th className="py-3 px-3 font-normal">Task</th>
                <th className="py-3 px-3 font-normal">Notes</th>
                <th className="py-3 px-4 font-normal text-right">Logged Time</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {employee.workLogs.map((log: any) => (
                <tr key={log.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4 font-mono text-zinc-400">{formatDate(log.workDate)}</td>
                  <td className="py-3 px-3 font-medium text-white">{log.task?.title}</td>
                  <td className="py-3 px-3 text-zinc-400">{log.description || "—"}</td>
                  <td className="py-3 px-4 text-right font-mono text-emerald-400 font-medium">
                    {log.hours}h {log.minutes > 0 ? `${log.minutes}m` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 4: Timesheets */}
      {activeTab === "timesheets" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Period</th>
                <th className="py-3 px-3 font-normal">Submitted At</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-4 font-normal text-right">Reviewed By</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {employee.timesheets.map((ts: any) => (
                <tr key={ts.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4 font-mono text-zinc-300">
                    {formatDate(ts.startDate)} — {formatDate(ts.endDate)}
                  </td>
                  <td className="py-3 px-3 text-zinc-400">{formatDate(ts.submittedAt)}</td>
                  <td className="py-3 px-3">
                    <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300">
                      {ts.status}
                    </span>
                  </td>
                  <td className="py-3 px-4 text-right text-zinc-400">
                    {ts.reviewedBy?.name || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 5: Attendance */}
      {activeTab === "attendance" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Date</th>
                <th className="py-3 px-3 font-normal">Check In</th>
                <th className="py-3 px-3 font-normal">Check Out</th>
                <th className="py-3 px-3 font-normal font-mono text-center">Total Hours</th>
                <th className="py-3 px-4 font-normal text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {employee.attendances.map((rec: any) => (
                <tr key={rec.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4 font-mono text-zinc-300">{formatDate(rec.date)}</td>
                  <td className="py-3 px-3 font-mono text-zinc-400">{formatTime(rec.checkIn)}</td>
                  <td className="py-3 px-3 font-mono text-zinc-400">{formatTime(rec.checkOut)}</td>
                  <td className="py-3 px-3 font-mono text-center text-emerald-400 font-medium">
                    {formatMinutesToDuration(rec.totalMinutes)}
                  </td>
                  <td className="py-3 px-4 text-right">
                    <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-400">
                      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
                      {rec.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
