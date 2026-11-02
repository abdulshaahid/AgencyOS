"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Building2,
  Mail,
  Phone,
  Globe,
  MapPin,
  FolderKanban,
  CheckCircle2,
  Clock,
  Layers,
  Calendar,
  AlertCircle,
  Plus,
} from "lucide-react";
import { formatDate, formatHours, getPriorityColor, getStatusColor } from "@/lib/utils";

interface ClientWorkspaceViewProps {
  client: any;
}

export function ClientWorkspaceView({ client }: ClientWorkspaceViewProps) {
  const [activeTab, setActiveTab] = useState<"overview" | "projects" | "tasks">("overview");

  const allTasks = client.projects.flatMap((p: any) => p.tasks);
  const activeProjects = client.projects.filter((p: any) => p.status === "ACTIVE");
  const completedProjects = client.projects.filter((p: any) => p.status === "COMPLETED");

  const pendingTasks = allTasks.filter((t: any) => t.status !== "COMPLETED");
  const completedTasks = allTasks.filter((t: any) => t.status === "COMPLETED");

  const now = new Date();
  const overdueTasks = allTasks.filter(
    (t: any) => t.dueDate && new Date(t.dueDate) < now && t.status !== "COMPLETED"
  );

  let totalLoggedMinutes = 0;
  for (const t of allTasks) {
    for (const log of t.workLogs || []) {
      totalLoggedMinutes += log.hours * 60 + log.minutes;
    }
  }

  return (
    <div className="space-y-6">
      {/* Back button */}
      <div>
        <Link
          href="/clients"
          className="inline-flex items-center gap-1.5 text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white transition-colors"
        >
          <ArrowLeft size={13} />
          <span>Back to Clients</span>
        </Link>
      </div>

      {/* Client Banner */}
      <div className="p-6 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-xl overflow-hidden bg-neutral-100 dark:bg-neutral-800 border border-[#EAEAEA] dark:border-[#303030] flex items-center justify-center font-bold text-2xl text-[#202020] dark:text-white flex-shrink-0">
            {client.name.charAt(0)}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
                {client.name}
              </h1>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 font-semibold">
                {client.status}
              </span>
            </div>
            <div className="text-xs text-[#888888] mt-0.5 flex flex-wrap items-center gap-2.5">
              <span>{client.companyName}</span>
              <span>•</span>
              <span>Contact: {client.contactPerson}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-[#888888] pt-4 md:pt-0 border-t md:border-t-0 border-[#EAEAEA] dark:border-[#303030]">
          <div className="flex items-center gap-1.5">
            <Mail size={13} />
            <span>{client.email}</span>
          </div>
          {client.phone && (
            <div className="flex items-center gap-1.5">
              <Phone size={13} />
              <span>{client.phone}</span>
            </div>
          )}
          {client.website && (
            <a
              href={client.website}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 hover:text-[#2CCB8F]"
            >
              <Globe size={13} />
              <span>Website</span>
            </a>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex items-center gap-1 border-b border-[#EAEAEA] dark:border-[#303030] pb-px text-xs font-medium">
        <button
          onClick={() => setActiveTab("overview")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors ${
            activeTab === "overview"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          Overview
        </button>
        <button
          onClick={() => setActiveTab("projects")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "projects"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <span>Projects</span>
          <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-black/5 dark:bg-white/10">
            {client.projects.length}
          </span>
        </button>
        <button
          onClick={() => setActiveTab("tasks")}
          className={`px-3.5 py-2 border-b-2 font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "tasks"
              ? "border-[#202020] dark:border-white text-[#202020] dark:text-white"
              : "border-transparent text-[#888888] hover:text-[#202020] dark:hover:text-white"
          }`}
        >
          <span>All Tasks</span>
          <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-black/5 dark:bg-white/10">
            {allTasks.length}
          </span>
        </button>
      </div>

      {/* Tab 1: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Active Projects</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1">
                {activeProjects.length}
              </div>
              <div className="text-[10px] text-[#888888]">{completedProjects.length} completed</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Pending Tasks</div>
              <div className="text-2xl font-bold text-blue-600 dark:text-blue-400 mt-1">
                {pendingTasks.length}
              </div>
              <div className="text-[10px] text-[#888888]">{completedTasks.length} completed</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Overdue Tasks</div>
              <div className="text-2xl font-bold text-rose-600 dark:text-rose-400 mt-1">
                {overdueTasks.length}
              </div>
              <div className="text-[10px] text-[#888888]">Past deadline</div>
            </div>

            <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
              <div className="text-[11px] text-[#888888] uppercase">Total Hours Spent</div>
              <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
                {Math.round((totalLoggedMinutes / 60) * 10) / 10}h
              </div>
              <div className="text-[10px] text-[#888888]">Logged team time</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-3">
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Account Lead & Address
              </h2>
              <div className="text-xs divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
                <div className="py-2 flex justify-between items-center">
                  <span className="text-[#888888]">Account Manager:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {client.accountManager?.name || "Direct Account"}
                  </span>
                </div>
                <div className="py-2 flex justify-between items-center">
                  <span className="text-[#888888]">Office Address:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {client.address || "Remote / Cloud Entity"}
                  </span>
                </div>
                <div className="py-2 flex justify-between items-center">
                  <span className="text-[#888888]">Account Established:</span>
                  <span className="font-medium text-neutral-800 dark:text-neutral-200">
                    {formatDate(client.createdAt)}
                  </span>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] space-y-3">
              <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
                Client Notes & SLA
              </h2>
              <p className="text-xs text-[#666666] dark:text-[#999999] leading-relaxed">
                {client.notes || "No special instructions recorded. Deliverables tracked across active project sprints."}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Projects */}
      {activeTab === "projects" && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {client.projects.map((proj: any) => (
            <Link
              key={proj.id}
              href={`/projects/${proj.id}`}
              className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all group flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="font-semibold text-sm text-[#202020] dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors">
                    {proj.name}
                  </span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded border uppercase font-medium ${getStatusColor(proj.status)}`}>
                    {proj.status}
                  </span>
                </div>
                <p className="text-xs text-[#666666] dark:text-[#999999] line-clamp-2">
                  {proj.description || "Active client project workspace."}
                </p>
              </div>

              <div className="mt-4 pt-3 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80 flex items-center justify-between text-xs text-[#888888]">
                <span>{proj.tasks.length} total tasks</span>
                <span>Deadline: {formatDate(proj.deadline)}</span>
              </div>
            </Link>
          ))}
        </div>
      )}

      {/* Tab 3: Tasks */}
      {activeTab === "tasks" && (
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Task ID</th>
                <th className="py-2.5 px-3 font-medium">Title</th>
                <th className="py-2.5 px-3 font-medium">Priority</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {allTasks.map((t: any) => (
                <tr key={t.id} className="hover:bg-black/2 dark:hover:bg-white/2">
                  <td className="py-3 px-4 font-mono text-[#888888]">{t.taskId}</td>
                  <td className="py-3 px-3 font-medium text-neutral-800 dark:text-neutral-200">{t.title}</td>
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
    </div>
  );
}
