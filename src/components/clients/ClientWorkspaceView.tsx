"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Mail,
  Phone,
  Globe,
  FolderKanban,
  CheckCircle2,
  Clock,
  Layers,
  Calendar,
  AlertCircle,
  Plus,
} from "lucide-react";
import { formatDate } from "@/lib/utils";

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
          className="inline-flex items-center gap-1.5 text-xs text-zinc-500 hover:text-white transition-colors"
        >
          <ArrowLeft size={13} />
          <span>Back to Customers</span>
        </Link>
      </div>

      {/* Client Banner */}
      <div className="p-6 rounded-2xl bg-[#141416] border border-white/[0.04] flex flex-col md:flex-row md:items-center justify-between gap-6">
        <div className="flex items-center gap-4">
          <div className="w-16 h-16 rounded-2xl overflow-hidden bg-zinc-800 border border-white/[0.08] flex items-center justify-center font-bold text-2xl text-white flex-shrink-0">
            {client.name.charAt(0)}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-semibold tracking-tight text-white">
                {client.name}
              </h1>
              <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-emerald-400 font-medium">
                {client.status}
              </span>
            </div>
            <div className="text-xs text-zinc-400 mt-1 flex flex-wrap items-center gap-2.5">
              <span>{client.companyName}</span>
              <span>•</span>
              <span>Contact: {client.contactPerson}</span>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs text-zinc-400 pt-4 md:pt-0 border-t md:border-t-0 border-white/[0.04]">
          <div className="flex items-center gap-1.5 font-mono">
            <Mail size={13} className="text-zinc-500" />
            <span>{client.email}</span>
          </div>
          {client.phone && (
            <div className="flex items-center gap-1.5 font-mono">
              <Phone size={13} className="text-zinc-500" />
              <span>{client.phone}</span>
            </div>
          )}
          {client.website && (
            <a
              href={client.website}
              target="_blank"
              rel="noreferrer"
              className="flex items-center gap-1.5 text-zinc-400 hover:text-white transition-colors"
            >
              <Globe size={13} className="text-zinc-500" />
              <span>Website</span>
            </a>
          )}
        </div>
      </div>

      {/* Tabs (Image 4 pill style) */}
      <div className="flex items-center gap-1 p-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs w-fit">
        <button
          onClick={() => setActiveTab("overview")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors ${
            activeTab === "overview"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          Overview
        </button>
        <button
          onClick={() => setActiveTab("projects")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "projects"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          <span>Projects</span>
          <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-white/[0.06] text-zinc-400 font-medium">
            {client.projects.length}
          </span>
        </button>
        <button
          onClick={() => setActiveTab("tasks")}
          className={`px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5 ${
            activeTab === "tasks"
              ? "bg-[#222226] text-white"
              : "text-zinc-500 hover:text-white"
          }`}
        >
          <span>All Tasks</span>
          <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-white/[0.06] text-zinc-400 font-medium">
            {allTasks.length}
          </span>
        </button>
      </div>

      {/* Tab 1: Overview */}
      {activeTab === "overview" && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Active Projects</div>
              <div className="text-2xl font-bold font-mono text-white mt-1">
                {activeProjects.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">{completedProjects.length} completed</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Pending Tasks</div>
              <div className="text-2xl font-bold font-mono text-blue-400 mt-1">
                {pendingTasks.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">{completedTasks.length} completed</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Overdue Tasks</div>
              <div className="text-2xl font-bold font-mono text-rose-400 mt-1">
                {overdueTasks.length}
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">Past target deadline</div>
            </div>

            <div className="p-4 rounded-2xl bg-[#141416] border border-white/[0.04]">
              <div className="text-[11px] text-zinc-500 uppercase">Logged Effort</div>
              <div className="text-2xl font-bold text-emerald-400 mt-1 font-mono">
                {Math.round((totalLoggedMinutes / 60) * 10) / 10}h
              </div>
              <div className="text-[10px] text-zinc-500 mt-0.5">Approved team time</div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-3">
              <h2 className="text-sm font-semibold text-white">
                Account Lead & Address
              </h2>
              <div className="text-xs divide-y divide-white/[0.04]">
                <div className="py-2.5 flex justify-between items-center">
                  <span className="text-zinc-500">Account Manager:</span>
                  <span className="font-medium text-zinc-200">
                    {client.accountManager?.name || "Direct Account"}
                  </span>
                </div>
                <div className="py-2.5 flex justify-between items-center">
                  <span className="text-zinc-500">Office Address:</span>
                  <span className="font-medium text-zinc-200">
                    {client.address || "100 Innovation Way, Tech Corridor"}
                  </span>
                </div>
              </div>
            </div>

            <div className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] space-y-3">
              <h2 className="text-sm font-semibold text-white">
                Engagement Summary
              </h2>
              <div className="text-xs divide-y divide-white/[0.04]">
                <div className="py-2.5 flex justify-between items-center">
                  <span className="text-zinc-500">Contract Status:</span>
                  <span className="font-medium text-emerald-400">
                    Active Partnership
                  </span>
                </div>
                <div className="py-2.5 flex justify-between items-center">
                  <span className="text-zinc-500">Projects Engaged:</span>
                  <span className="font-medium text-zinc-200 font-mono">
                    {client.projects.length} workspaces
                  </span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Projects */}
      {activeTab === "projects" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Project</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-3 font-normal font-mono text-center">Tasks</th>
                <th className="py-3 px-3 font-normal font-mono text-center">Budget</th>
                <th className="py-3 px-4 font-normal text-right">Deadline</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {client.projects.map((p: any) => (
                <tr key={p.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4 font-medium text-white">
                    <Link href={`/projects/${p.id}`} className="hover:text-emerald-400 transition-colors">
                      {p.name}
                    </Link>
                  </td>
                  <td className="py-3 px-3">
                    <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300">
                      {p.status}
                    </span>
                  </td>
                  <td className="py-3 px-3 font-mono text-center text-zinc-300">
                    {p.tasks.length} tasks
                  </td>
                  <td className="py-3 px-3 font-mono text-center text-emerald-400 font-medium">
                    ${Number(p.budget || 0).toLocaleString()}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-zinc-400">
                    {formatDate(p.deadline)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Tab 3: All Tasks */}
      {activeTab === "tasks" && (
        <div className="rounded-2xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Task ID & Title</th>
                <th className="py-3 px-3 font-normal">Project</th>
                <th className="py-3 px-3 font-normal">Priority</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-4 font-normal text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {allTasks.map((t: any) => (
                <tr key={t.id} className="hover:bg-white/[0.02]">
                  <td className="py-3 px-4">
                    <span className="font-mono text-zinc-500 mr-2">{t.taskId}</span>
                    <span className="font-medium text-white">{t.title}</span>
                  </td>
                  <td className="py-3 px-3 text-zinc-400">{t.project?.name}</td>
                  <td className="py-3 px-3">
                    <span className="px-2 py-0.5 rounded text-[10px] uppercase font-mono bg-white/[0.06] text-zinc-300">
                      {t.priority}
                    </span>
                  </td>
                  <td className="py-3 px-3">
                    <span className="text-zinc-300 text-[11px]">{t.status.replace("_", " ")}</span>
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
    </div>
  );
}
