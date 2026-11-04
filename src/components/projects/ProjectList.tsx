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
  X,
} from "lucide-react";
import { formatDate } from "@/lib/utils";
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
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              Client Projects
            </h1>
            <span className="text-xs px-2 py-0.5 rounded-full bg-white/[0.06] text-zinc-400 font-mono">
              {projects.length}
            </span>
          </div>
          <p className="text-xs text-zinc-400 mt-1">
            Active engagements, milestones, and deliverable sprint workspaces.
          </p>
        </div>

        {canCreate && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-zinc-950 text-xs font-medium hover:bg-zinc-200 transition-colors"
          >
            <Plus size={14} />
            <span>New Project</span>
          </button>
        )}
      </div>

      {/* Projects Grid (Borderless flat dark cards) */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {projects.map((proj) => {
          const completedTasks = proj.tasks.filter((t: any) => t.status === "COMPLETED").length;
          const totalTasks = proj.tasks.length;
          const percent = totalTasks > 0 ? Math.round((completedTasks / totalTasks) * 100) : 0;

          return (
            <Link
              key={proj.id}
              href={`/projects/${proj.id}`}
              className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] hover:bg-[#18181b] transition-all flex flex-col justify-between group"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300 font-medium">
                    {proj.client?.name}
                  </span>
                  <span className="text-[10px] px-2 py-0.5 rounded uppercase font-medium bg-white/[0.06] text-zinc-400">
                    {proj.status}
                  </span>
                </div>

                <h3 className="font-semibold text-sm text-white group-hover:text-emerald-400 transition-colors line-clamp-1 mb-1.5">
                  {proj.name}
                </h3>

                <p className="text-xs text-zinc-400 line-clamp-2 leading-relaxed">
                  {proj.description || "Active client workspace and deliverable tracker."}
                </p>
              </div>

              <div className="mt-6 pt-4 border-t border-white/[0.04] space-y-3">
                {/* Progress bar */}
                <div>
                  <div className="flex justify-between text-[11px] text-zinc-400 mb-1.5">
                    <span>Progress ({completedTasks}/{totalTasks} tasks)</span>
                    <span className="font-mono font-medium text-zinc-300">{percent}%</span>
                  </div>
                  <div className="w-full bg-[#222226] h-1.5 rounded-full overflow-hidden">
                    <div
                      className="bg-emerald-400 h-full rounded-full transition-all duration-300"
                      style={{ width: `${percent}%` }}
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between text-xs text-zinc-500">
                  <span>Lead: {proj.projectManager?.name?.split(" ")[0] || "Team"}</span>
                  <span className="flex items-center gap-1 group-hover:text-white transition-colors">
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
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#141416] rounded-2xl border border-white/[0.08] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Create New Project
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Add a client project workspace and assign management leadership.
                </p>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="p-1 rounded-md text-zinc-500 hover:text-white hover:bg-white/[0.06]"
              >
                <X size={16} />
              </button>
            </div>

            {error && (
              <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400 mb-4">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Project Title *
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. NextGen Web Platform & Mobile SDK"
                  className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Client *
                  </label>
                  <select
                    required
                    value={clientId}
                    onChange={(e) => setClientId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    {clients.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Lead Manager
                  </label>
                  <select
                    value={projectManagerId}
                    onChange={(e) => setProjectManagerId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    <option value="">-- Assign Manager --</option>
                    {managers.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Budget ($ USD)
                  </label>
                  <input
                    type="number"
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Estimated Hours
                  </label>
                  <input
                    type="number"
                    value={estimatedHours}
                    onChange={(e) => setEstimatedHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Target Completion Date
                  </label>
                  <input
                    type="date"
                    value={deadline}
                    onChange={(e) => setDeadline(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Scope Summary
                </label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Outline key deliverables, technical requirements, and milestones..."
                  className="w-full p-3 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-white/20 text-xs"
                />
              </div>

              <div className="pt-4 flex items-center justify-end gap-2 border-t border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-1.5 rounded-lg bg-white text-zinc-950 font-medium hover:bg-zinc-200 transition-colors disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Create Project"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
