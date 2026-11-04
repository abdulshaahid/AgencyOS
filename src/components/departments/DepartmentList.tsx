"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Plus, Users, FolderKanban, Network, ArrowRight, X } from "lucide-react";
import { createDepartmentAction } from "@/lib/departments/actions";

interface DepartmentListProps {
  departments: any[];
  managers: any[];
  isAdmin: boolean;
}

export function DepartmentList({ departments, managers, isAdmin }: DepartmentListProps) {
  const [showAddModal, setShowAddModal] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [headId, setHeadId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("name", name);
    formData.append("description", description);
    if (headId) formData.append("headId", headId);

    const res = await createDepartmentAction(formData);
    if (res?.error) {
      setError(res.error);
      setLoading(false);
    } else {
      setShowAddModal(false);
      setName("");
      setDescription("");
      setHeadId("");
      setLoading(false);
      window.location.reload();
    }
  };

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight text-white">
              Departments
            </h1>
            <span className="text-xs px-2 py-0.5 rounded-full bg-white/[0.06] text-zinc-400 font-mono">
              {departments.length}
            </span>
          </div>
          <p className="text-xs text-zinc-400 mt-1">
            Organizational divisions, cross-functional teams, and resource distribution.
          </p>
        </div>

        {isAdmin && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-zinc-950 text-xs font-medium hover:bg-zinc-200 transition-colors"
          >
            <Plus size={14} />
            <span>Add Department</span>
          </button>
        )}
      </div>

      {/* Grid of Department Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {departments.map((dept) => {
          const completedTasks = dept.tasks.filter((t: any) => t.status === "COMPLETED").length;
          const totalTasks = dept.tasks.length;
          return (
            <Link
              key={dept.id}
              href={`/departments/${dept.id}`}
              className="p-5 rounded-2xl bg-[#141416] border border-white/[0.04] hover:bg-[#18181b] transition-all flex flex-col justify-between group"
            >
              <div>
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-lg bg-[#1a1a1e] border border-white/[0.04] flex items-center justify-center text-zinc-300">
                      <Network size={16} />
                    </div>
                    <span className="font-semibold text-sm text-white group-hover:text-emerald-400 transition-colors">
                      {dept.name}
                    </span>
                  </div>
                  <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-zinc-400 font-medium">
                    {dept.status}
                  </span>
                </div>

                <p className="text-xs text-zinc-400 line-clamp-2 mt-2 leading-relaxed">
                  {dept.description || "Core organizational team responsible for client deliverables."}
                </p>
              </div>

              <div className="mt-6 pt-4 border-t border-white/[0.04] flex items-center justify-between text-xs text-zinc-500">
                <div className="flex items-center gap-3">
                  <span className="flex items-center gap-1">
                    <Users size={13} className="text-zinc-400" />
                    <span>{dept.employees?.length || 0} members</span>
                  </span>
                  <span className="flex items-center gap-1">
                    <FolderKanban size={13} className="text-zinc-400" />
                    <span>{totalTasks} tasks</span>
                  </span>
                </div>

                <span className="flex items-center gap-1 group-hover:text-white transition-colors">
                  <span>View</span>
                  <ArrowRight size={12} />
                </span>
              </div>
            </Link>
          );
        })}
      </div>

      {/* Add Department Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#141416] rounded-2xl border border-white/[0.08] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Add New Department
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Create an organizational unit and designate management leadership.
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
                  Department Name *
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Mobile Engineering"
                  className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Department Head / Manager
                </label>
                <select
                  value={headId}
                  onChange={(e) => setHeadId(e.target.value)}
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
                  Description
                </label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Department mission, functional responsibilities, and deliverable scope..."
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
                  {loading ? "Creating..." : "Create Department"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
