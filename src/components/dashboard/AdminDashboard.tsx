"use client";

import React from "react";
import {
  Users,
  Building2,
  FolderKanban,
  CheckCircle2,
  Clock,
  AlertCircle,
  TrendingUp,
  ArrowUpRight,
  Briefcase,
  Layers,
  CalendarCheck2,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from "recharts";
import Link from "next/link";
import { formatDate } from "@/lib/utils";

interface AdminDashboardProps {
  data: any;
}

const COLORS = ["#2CCB8F", "#5389C9", "#D99A36", "#888888", "#DC5757"];

export function AdminDashboard({ data }: AdminDashboardProps) {
  const { stats, clientHoursData, departmentWorkload, weeklyHours, recentActivity, projects } = data;

  const statCards = [
    { label: "Active Employees", value: stats.activeEmployees, sub: `${stats.totalEmployees} total onboarded`, icon: Users, href: "/employees" },
    { label: "Active Projects", value: stats.activeProjects, sub: `${stats.activeClients} active clients`, icon: FolderKanban, href: "/projects" },
    { label: "Tasks In Progress", value: stats.tasksInProgress, sub: `${stats.tasksUnderReview} awaiting review`, icon: Layers, href: "/projects" },
    { label: "Total Logged Hours", value: `${stats.totalLoggedHours}h`, sub: "Across all teams", icon: Clock, href: "/timesheets" },
    { label: "Today's Attendance", value: stats.todayPresentCount, sub: `${stats.todayLateCount} late arrivals`, icon: CalendarCheck2, href: "/attendance" },
    { label: "Completed Tasks", value: stats.tasksCompleted, sub: `${stats.overdueTasks} overdue`, icon: CheckCircle2, href: "/projects" },
  ];

  return (
    <div className="space-y-8">
      {/* Page Header */}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
          Company Overview
        </h1>
        <p className="text-xs text-[#888888] mt-1">
          High-level operational metrics, workforce velocity, and delivery health.
        </p>
      </div>

      {/* KPI Metrics Grid */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <Link
              key={card.label}
              href={card.href}
              className="p-3.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all group"
            >
              <div className="flex items-center justify-between text-[#888888] mb-2">
                <span className="text-[11px] font-medium uppercase tracking-wider">
                  {card.label}
                </span>
                <Icon size={14} className="group-hover:text-[#2CCB8F] transition-colors" />
              </div>
              <div className="text-xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
                {card.value}
              </div>
              <div className="text-[11px] text-[#888888] mt-0.5 truncate">
                {card.sub}
              </div>
            </Link>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Weekly Working Hours */}
        <div className="lg:col-span-2 p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E]">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Weekly Working Hours
              </h2>
              <p className="text-xs text-[#888888]">Logged team hours by weekday</p>
            </div>
            <span className="text-xs font-medium text-[#239B70] bg-[#2CCB8F]/10 px-2 py-0.5 rounded">
              Current Week
            </span>
          </div>

          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={weeklyHours}>
                <XAxis dataKey="day" stroke="#888888" fontSize={11} tickLine={false} />
                <YAxis stroke="#888888" fontSize={11} tickLine={false} unit="h" />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#1F1F1F",
                    border: "none",
                    borderRadius: "6px",
                    color: "#FFF",
                    fontSize: "12px",
                  }}
                  cursor={{ fill: "rgba(0,0,0,0.04)" }}
                />
                <Bar dataKey="hours" fill="#2CCB8F" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Client Time Distribution */}
        <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] flex flex-col justify-between">
          <div>
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Hours by Client
            </h2>
            <p className="text-xs text-[#888888] mb-4">Allocation across top accounts</p>
          </div>

          <div className="space-y-3 my-auto">
            {clientHoursData.slice(0, 5).map((c: any, i: number) => (
              <div key={c.name} className="flex flex-col gap-1 text-xs">
                <div className="flex justify-between items-center">
                  <span className="font-medium text-[#202020] dark:text-neutral-200 truncate max-w-[160px]">
                    {c.name}
                  </span>
                  <span className="text-[#888888] font-mono">{c.hours} hrs</span>
                </div>
                <div className="w-full bg-[#FAFAF9] dark:bg-[#252525] h-1.5 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full"
                    style={{
                      backgroundColor: COLORS[i % COLORS.length],
                      width: `${Math.min(100, (c.hours / 40) * 100)}%`,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>

          <Link
            href="/clients"
            className="text-xs text-[#239B70] hover:underline flex items-center justify-between pt-3 border-t border-[#EAEAEA] dark:border-[#303030]"
          >
            <span>View all clients</span>
            <ArrowUpRight size={13} />
          </Link>
        </div>
      </div>

      {/* Tables Row: Department Workload & Active Projects */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Department Workload */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Department Workload
            </h2>
            <Link href="/departments" className="text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white">
              Manage →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase tracking-wider text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
                <tr>
                  <th className="py-2.5 px-4 font-medium">Department</th>
                  <th className="py-2.5 px-3 font-medium text-center">Team</th>
                  <th className="py-2.5 px-3 font-medium text-center">Active Tasks</th>
                  <th className="py-2.5 px-4 font-medium text-right">Logged Hours</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                {departmentWorkload.map((d: any) => (
                  <tr key={d.name} className="hover:bg-black/2 dark:hover:bg-white/2 transition-colors">
                    <td className="py-3 px-4 font-medium text-[#202020] dark:text-neutral-200">
                      {d.name}
                    </td>
                    <td className="py-3 px-3 text-center text-[#888888]">{d.employees}</td>
                    <td className="py-3 px-3 text-center">
                      <span className="px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300 font-medium">
                        {d.activeTasks}
                      </span>
                    </td>
                    <td className="py-3 px-4 text-right font-mono text-[#888888]">
                      {d.hours}h
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Project Delivery Progress */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Active Projects Progress
            </h2>
            <Link href="/projects" className="text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white">
              All Projects →
            </Link>
          </div>
          <div className="p-4 space-y-4">
            {projects.map((p: any) => (
              <div key={p.id} className="text-xs space-y-1.5">
                <div className="flex items-center justify-between">
                  <div className="truncate max-w-[240px]">
                    <div className="font-medium text-[#202020] dark:text-neutral-100">
                      {p.name}
                    </div>
                    <div className="text-[10px] text-[#888888]">{p.client}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] text-[#888888]">
                      {p.completedTasks}/{p.totalTasks} done
                    </span>
                    <span className="font-semibold font-mono text-[#202020] dark:text-neutral-200">
                      {p.percentage}%
                    </span>
                  </div>
                </div>
                <div className="w-full bg-[#FAFAF9] dark:bg-[#252525] h-2 rounded-full overflow-hidden">
                  <div
                    className="h-full rounded-full transition-all duration-300 bg-[#2CCB8F]"
                    style={{ width: `${p.percentage}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent Activity Audit Trail */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FFFFFF] dark:bg-[#1E1E1E] p-5">
        <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100 mb-3">
          Recent Review & Activity Stream
        </h2>
        <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
          {recentActivity.map((act: any) => (
            <div key={act.id} className="py-2.5 flex items-center justify-between text-xs">
              <div className="flex items-center gap-2.5">
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                    act.action === "APPROVED"
                      ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300"
                      : act.action === "REVISION_REQUESTED"
                      ? "bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300"
                      : "bg-blue-100 text-blue-800 dark:bg-blue-950/60 dark:text-blue-300"
                  }`}
                >
                  {act.action.replace("_", " ")}
                </span>
                <span className="text-[#202020] dark:text-neutral-200 font-medium">
                  {act.task.title}
                </span>
                <span className="text-[10px] text-[#888888] font-mono">
                  ({act.task.taskId})
                </span>
              </div>
              <div className="text-[11px] text-[#888888]">
                by {act.reviewer.name} • {formatDate(act.createdAt, "MMM d, h:mm a")}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

