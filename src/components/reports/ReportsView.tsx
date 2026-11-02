"use client";

import React, { useState } from "react";
import {
  BarChart3,
  Download,
  Users,
  Building2,
  FolderKanban,
  Network,
  Clock,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
} from "recharts";

interface ReportsViewProps {
  data: any;
}

export function ReportsView({ data }: ReportsViewProps) {
  const { employeeReports, clientReports, projectReports, departmentReports } = data;
  const [activeTab, setActiveTab] = useState<"employees" | "clients" | "projects" | "departments">("employees");

  // CSV Export utility
  const exportToCSV = (rows: any[], filename: string) => {
    if (!rows || !rows.length) return;
    const separator = ",";
    const keys = Object.keys(rows[0]).filter((k) => k !== "id");
    const csvContent =
      keys.join(separator) +
      "\n" +
      rows
        .map((row) =>
          keys
            .map((k) => {
              let cell = row[k] === null || row[k] === undefined ? "" : row[k];
              cell = cell instanceof Date ? cell.toLocaleString() : cell.toString();
              cell = cell.replace(/"/g, '""');
              if (cell.search(/("|,|\n)/g) >= 0) cell = `"${cell}"`;
              return cell;
            })
            .join(separator)
        )
        .join("\n");

    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const link = document.createElement("a");
    const url = URL.createObjectURL(blob);
    link.setAttribute("href", url);
    link.setAttribute("download", `${filename}.csv`);
    link.style.visibility = "hidden";
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Operations & Performance Reports
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Data-backed metrics computed from approved timesheets, deliverable completions, and project budgets.
          </p>
        </div>

        <button
          onClick={() => {
            if (activeTab === "employees") exportToCSV(employeeReports, "agencyos_employee_report");
            if (activeTab === "clients") exportToCSV(clientReports, "agencyos_client_report");
            if (activeTab === "projects") exportToCSV(projectReports, "agencyos_project_report");
            if (activeTab === "departments") exportToCSV(departmentReports, "agencyos_department_report");
          }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] text-xs font-medium text-neutral-800 dark:text-neutral-200 hover:bg-black/5 dark:hover:bg-white/5 transition-colors shadow-xs"
        >
          <Download size={13} />
          <span>Export CSV</span>
        </button>
      </div>

      {/* Report Category Tabs */}
      <div className="flex items-center gap-1 border-b border-[#EAEAEA] dark:border-[#303030] pb-px text-xs font-medium">
        <button
          onClick={() => setActiveTab("employees")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "employees"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <Users size={13} />
          <span>Employee Output</span>
        </button>

        <button
          onClick={() => setActiveTab("projects")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "projects"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <FolderKanban size={13} />
          <span>Project Progress</span>
        </button>

        <button
          onClick={() => setActiveTab("clients")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "clients"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <Building2 size={13} />
          <span>Client Allocation</span>
        </button>

        <button
          onClick={() => setActiveTab("departments")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "departments"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <Network size={13} />
          <span>Department Workload</span>
        </button>
      </div>

      {/* Tab 1: Employee Output */}
      {activeTab === "employees" && (
        <div className="space-y-6">
          <div className="p-5 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-[#888888] mb-4">
              Logged Hours by Employee (Approved vs Pending Timesheets)
            </h3>
            <div className="h-60 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={employeeReports}>
                  <XAxis dataKey="name" stroke="#888888" fontSize={11} tickLine={false} />
                  <YAxis stroke="#888888" fontSize={11} tickLine={false} unit="h" />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#1F1F1F",
                      border: "none",
                      borderRadius: "6px",
                      color: "#FFF",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="totalHours" name="Total Hours" fill="#2CCB8F" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="approvedHours" name="Approved Hours" fill="#5389C9" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
                <tr>
                  <th className="py-2.5 px-4 font-medium">Employee</th>
                  <th className="py-2.5 px-3 font-medium">Department</th>
                  <th className="py-2.5 px-3 font-medium text-center font-mono">Approved Hours</th>
                  <th className="py-2.5 px-3 font-medium text-center font-mono">Total Hours</th>
                  <th className="py-2.5 px-3 font-medium text-center">Completed Tasks</th>
                  <th className="py-2.5 px-3 font-medium text-center">Overdue</th>
                  <th className="py-2.5 px-4 font-medium text-right font-mono">Attendance Days</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                {employeeReports.map((emp: any) => (
                  <tr key={emp.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                    <td className="py-3 px-4 font-semibold text-neutral-800 dark:text-neutral-100">
                      {emp.name} <span className="font-mono text-[10px] text-[#888888]">({emp.employeeId})</span>
                    </td>
                    <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">{emp.department}</td>
                    <td className="py-3 px-3 text-center font-mono text-[#5389C9] font-semibold">{emp.approvedHours}h</td>
                    <td className="py-3 px-3 text-center font-mono font-bold text-[#2CCB8F]">{emp.totalHours}h</td>
                    <td className="py-3 px-3 text-center font-semibold text-emerald-600">{emp.completedTasks}</td>
                    <td className="py-3 px-3 text-center font-semibold text-rose-600">{emp.overdueTasks}</td>
                    <td className="py-3 px-4 text-right font-mono text-[#888888]">{emp.attendanceDays} days</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Tab 2: Project Progress */}
      {activeTab === "projects" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Project</th>
                <th className="py-2.5 px-3 font-medium">Client</th>
                <th className="py-2.5 px-3 font-medium text-center font-mono">Actual / Est Hours</th>
                <th className="py-2.5 px-3 font-medium text-center">Tasks Done</th>
                <th className="py-2.5 px-3 font-medium text-center">Overdue</th>
                <th className="py-2.5 px-4 font-medium text-right">Completion Rate</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {projectReports.map((p: any) => (
                <tr key={p.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-semibold text-neutral-800 dark:text-neutral-100">{p.name}</td>
                  <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">{p.client}</td>
                  <td className="py-3 px-3 text-center font-mono">
                    <span className="font-bold text-[#2CCB8F]">{p.actualHours}h</span> / {p.estimatedHours}h
                  </td>
                  <td className="py-3 px-3 text-center">{p.completedTasks}/{p.totalTasks}</td>
                  <td className="py-3 px-3 text-center text-rose-600 font-semibold">{p.overdueTasks}</td>
                  <td className="py-3 px-4 text-right font-mono font-bold">{p.completionRate}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: Client Allocation */}
      {activeTab === "clients" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Client</th>
                <th className="py-2.5 px-3 font-medium">Company</th>
                <th className="py-2.5 px-3 font-medium text-center font-mono">Total Projects</th>
                <th className="py-2.5 px-3 font-medium text-center">Active Tasks</th>
                <th className="py-2.5 px-3 font-medium text-center">Completed Tasks</th>
                <th className="py-2.5 px-4 font-medium text-right font-mono">Total Hours Logged</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {clientReports.map((c: any) => (
                <tr key={c.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-semibold text-neutral-800 dark:text-neutral-100">{c.name}</td>
                  <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">{c.company}</td>
                  <td className="py-3 px-3 text-center font-mono font-medium">{c.totalProjects}</td>
                  <td className="py-3 px-3 text-center text-blue-600 font-semibold">{c.activeTasks}</td>
                  <td className="py-3 px-3 text-center text-emerald-600 font-semibold">{c.completedTasks}</td>
                  <td className="py-3 px-4 text-right font-mono font-bold text-[#2CCB8F]">{c.totalHours}h</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 4: Department Workload */}
      {activeTab === "departments" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Department</th>
                <th className="py-2.5 px-3 font-medium text-center font-mono">Specialists</th>
                <th className="py-2.5 px-3 font-medium text-center font-mono">In Progress Tasks</th>
                <th className="py-2.5 px-3 font-medium text-center font-mono">Total Tasks</th>
                <th className="py-2.5 px-4 font-medium text-right font-mono">Total Hours Logged</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {departmentReports.map((d: any) => (
                <tr key={d.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-semibold text-neutral-800 dark:text-neutral-100">{d.name}</td>
                  <td className="py-3 px-3 text-center font-mono font-medium">{d.employeeCount}</td>
                  <td className="py-3 px-3 text-center font-mono text-blue-600 font-semibold">{d.activeTasks}</td>
                  <td className="py-3 px-3 text-center font-mono">{d.totalTasks}</td>
                  <td className="py-3 px-4 text-right font-mono font-bold text-[#2CCB8F]">{d.totalHours}h</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
