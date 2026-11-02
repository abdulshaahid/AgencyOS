"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  FolderKanban,
  Plus,
  ArrowRight,
  Clock,
  CheckCircle2,
  Calendar,
  Layers,
} from "lucide-react";
import { formatDate, getPriorityColor, getStatusColor } from "@/lib/utils";
import { createProjectAction } from "@/lib/projects/actions";
import { Priority, ProjectStatus } from "@prisma/client";

interface ProjectListProps {
  projects: any[];
  clients: any[];
  managers: any[];
  departments: any[];
  canCreate: boolean;
}

export function ProjectList({
  projects,
  clients,
  managers,
  departments,
  canCreate,
}: ProjectListProps) {
  const [showAddModal, setShowAddModal] = useState(false);
  const [name, setName] = useState("");
  const [clientId, setClientId] = useState(clients[0]?.id || "");
  const [description, setDescription] = useState("");
  const [projectManagerId, setProjectManagerId] = useState("");
  const [priority, setPriority] = useState<Priority>(Priority.MEDIUM);
  const [estimatedHours, setEstimatedHours] = useState("100");
  const [budget, setBudget] = useState("15000");
  const [deadline, setDeadline] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("name", name);
    formData.append("clientId", clientId);
    formData.append("description", description);
    if (projectManagerId) formData.append("projectManagerId", projectManagerId);
    formData.append("priority", priority);
    formData.append("estimatedHours", estimatedHours);
    formData.append("budget", budget);
    if (deadline) formData.append("deadline", deadline);

    const res = await createProjectAction(formData);
    if (res?.error) {
      setError(res.error);
      setLoading(false);
    } else {
      setShowAddModal(false);
      setLoading(false);
      window.location.reload();
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Client Projects
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Active engagements, milestones, and deliverable sprint workspaces.
          </p>
        </div>

        {canCreate && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
          >
            <Plus size={14} />
            <span>New Project</span>
          </button>
        )}
      </div>

      {/* Projects Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {projects.map((proj) => {
          const completedTasks = proj.tasks.filter((t: any) => t.status === "COMPLETED").length;
          const totalTasks = proj.tasks.length;
          const percent = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 0;

          return (
            <Link
              key={proj.id}
              href={`/projects/${proj.id}`}
              className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all flex flex-col justify-between group"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded border font-semibold text-neutral-600 dark:text-neutral-300">
                    {proj.client?.name}
                  </span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded border uppercase font-medium ${getStatusColor(proj.status)}`}>
                    {proj.status}
                  </span>
                </div>

                <h3 className="font-semibold text-sm text-[#202020] dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors line-clamp-1 mb-1">
                  {proj.name}
                </h3>

                <p className="text-xs text-[#666666] dark:text-[#999999] line-clamp-2 leading-relaxed">
                  {proj.description || "Active client workspace and deliverable tracker."}
                </p>
              </div>

              <div className="mt-6 pt-4 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80 space-y-3">
                {/* Progress bar */}
                <div>
                  <div className="flex justify-between text-[11px] text-[#888888] mb-1">
                    <span>Progress ({completedTasks}/{totalTasks} tasks)</span>
                    <span className="font-mono font-medium text-neutral-800 dark:text-neutral-200">{percent}%</span>
                  </div>
                  <div className="w-full bg-[#FAFAF9] dark:bg-[#252525] h-1.5 rounded-full overflow-hidden">
                    <div
                      className="bg-[#2CCB8F] h-full rounded-full transition-all duration-300"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between text-xs text-[#888888]">
                  <span>Lead: {proj.projectManager?.name?.split(" ")[0] || "Team"}</span>
                  <span className="flex items-center gap-1 group-hover:text-[#202020] dark:group-hover:text-white">
                    Workspace <ArrowRight size={12} />
                  </span>
                </div>
              </div>
            </Link>
          );
        })}
      </div>

      {/* Add Project Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Create New Project
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Add a client project workspace and assign management leadership.
            </p>

            {error && (
              <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Project Title *
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Next.js E-Commerce Redesign"
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Client *
                  </label>
                  <select
                    required
                    value={clientId}
                    onChange={(e) => setClientId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    {clients.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Project Manager
                  </label>
                  <select
                    value={projectManagerId}
                    onChange={(e) => setProjectManagerId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value="">-- Direct Assignment --</option>
                    {managers.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name} ({m.role})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Description
                </label>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Objectives, deliverables, and scope..."
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Priority
                  </label>
                  <select
                    value={priority}
                    onChange={(e) => setPriority(e.target.value as Priority)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value={Priority.LOW}>Low</option>
                    <option value={Priority.MEDIUM}>Medium</option>
                    <option value={Priority.HIGH}>High</option>
                    <option value={Priority.URGENT}>Urgent</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Est. Hours
                  </label>
                  <input
                    type="number"
                    value={estimatedHours}
                    onChange={(e) => setEstimatedHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none font-mono"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Budget ($)
                  </label>
                  <input
                    type="number"
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Target Deadline
                </label>
                <input
                  type="date"
                  value={deadline}
                  onChange={(e) => setDeadline(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] text-white dark:bg-white dark:text-[#202020] font-medium hover:opacity-90 disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Save Project"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
