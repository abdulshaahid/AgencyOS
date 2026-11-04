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
          <h1 className="text-2xl font-semibold tracking-tight text-white">
            Operations & Performance Reports
          </h1>
          <p className="text-xs text-zinc-400 mt-1">
            Metrics calculated from persistent timesheets, task deliverables, and budgets.
          </p>
        </div>

        <button
          onClick={() => {
            if (activeTab === "employees") exportToCSV(employeeReports, "agencyos_employee_report");
            if (activeTab === "clients") exportToCSV(clientReports, "agencyos_client_report");
            if (activeTab === "projects") exportToCSV(projectReports, "agencyos_project_report");
            if (activeTab === "departments") exportToCSV(departmentReports, "agencyos_department_report");
          }}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-xs font-medium text-white hover:bg-[#222226] transition-colors"
        >
          <Download size={13} />
          <span>Export CSV</span>
        </button>
      </div>

      {/* Category Tabs (Image 4 pill style) */}
      <div className="flex items-center gap-1 p-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs w-fit">
        <button
          onClick={() => setActiveTab("employees")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "employees"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Employee Productivity
        </button>
        <button
          onClick={() => setActiveTab("clients")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "clients"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Client Engagement
        </button>
        <button
          onClick={() => setActiveTab("projects")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "projects"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Project Profitability
        </button>
        <button
          onClick={() => setActiveTab("departments")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "departments"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Department Load
        </button>
      </div>

      {/* Chart Preview (Flat, zero glow, monochrome/emerald) */}
      <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-4">
        <h3 className="text-xs font-semibold text-white">
          {activeTab === "employees" && "Logged Hours by Employee"}
          {activeTab === "clients" && "Total Hours Logged per Client"}
          {activeTab === "projects" && "Hours Spent vs Budgeted"}
          {activeTab === "departments" && "Hours Logged by Department"}
        </h3>

        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={
                activeTab === "employees"
                  ? employeeReports
                  : activeTab === "clients"
                  ? clientReports
                  : activeTab === "projects"
                  ? projectReports
                  : departmentReports
              }
              margin={{ top: 10, right: 10, left: -20, bottom: 0 }}
            >
              <XAxis
                dataKey="name"
                stroke="#52525b"
                fontSize={11}
                tickLine={false}
                axisLine={false}
              />
              <YAxis
                stroke="#52525b"
                fontSize={11}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#18181b",
                  border: "1px solid rgba(255,255,255,0.08)",
                  borderRadius: "8px",
                  fontSize: "12px",
                  color: "#fff",
                }}
              />
              <Bar dataKey="totalHours" fill="#34d399" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Database Table (Borderless, Image 2 style) */}
      <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
        <table className="w-full text-xs text-left">
          <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
            <tr>
              <th className="py-3 px-4 font-normal">Name</th>
              <th className="py-3 px-3 font-normal">Scope / Team</th>
              <th className="py-3 px-3 font-normal font-mono text-center">Tasks Completed</th>
              <th className="py-3 px-3 font-normal font-mono text-center">Total Hours</th>
              <th className="py-3 px-4 font-normal text-right">Metric Value</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.03]">
            {(activeTab === "employees"
              ? employeeReports
              : activeTab === "clients"
              ? clientReports
              : activeTab === "projects"
              ? projectReports
              : departmentReports
            ).map((row: any, i: number) => (
              <tr key={i} className="hover:bg-white/[0.02]">
                <td className="py-3 px-4 font-medium text-white">{row.name}</td>
                <td className="py-3 px-3 text-zinc-400">
                  {row.department || row.client || "Core Operations"}
                </td>
                <td className="py-3 px-3 font-mono text-center text-zinc-300">
                  {row.completedTasks ?? "—"}
                </td>
                <td className="py-3 px-3 font-mono text-center text-emerald-400 font-medium">
                  {row.totalHours}h
                </td>
                <td className="py-3 px-4 font-mono text-right text-zinc-300">
                  {row.budget ? `$${Number(row.budget).toLocaleString()}` : `${row.totalHours} hrs`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Bottom summary row (Image 2 style) */}
        <div className="px-4 py-2.5 bg-[#111113] border-t border-white/[0.04] flex items-center justify-between text-[11px] text-zinc-500 font-mono">
          <div>
            Total: <span className="text-zinc-300 font-medium">
              {(activeTab === "employees"
                ? employeeReports
                : activeTab === "clients"
                ? clientReports
                : activeTab === "projects"
                ? projectReports
                : departmentReports
              ).length} records
            </span>
          </div>
          <div>
            Sum: <span className="text-zinc-300 font-medium">
              {(activeTab === "employees"
                ? employeeReports
                : activeTab === "clients"
                ? clientReports
                : activeTab === "projects"
                ? projectReports
                : departmentReports
              ).reduce((acc: number, r: any) => acc + (r.totalHours || 0), 0)}h total
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
