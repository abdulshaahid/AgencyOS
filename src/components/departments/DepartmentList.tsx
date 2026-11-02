"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Plus, Users, FolderKanban, CheckCircle2, Network, ArrowRight } from "lucide-react";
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
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Departments
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Organizational divisions, cross-functional teams, and resource distribution.
          </p>
        </div>

        {isAdmin && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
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
              className="p-5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] hover:border-[#CCCCCC] dark:hover:border-[#444444] transition-all flex flex-col justify-between group"
            >
              <div>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <div className="w-8 h-8 rounded-lg bg-[#FAFAF9] dark:bg-[#252525] border border-[#EAEAEA] dark:border-[#303030] flex items-center justify-center text-[#202020] dark:text-white">
                      <Network size={16} />
                    </div>
                    <span className="font-semibold text-sm text-[#202020] dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors">
                      {dept.name}
                    </span>
                  </div>
                  <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
                    {dept.status}
                  </span>
                </div>

                <p className="text-xs text-[#666666] dark:text-[#999999] line-clamp-2 mt-1 leading-relaxed">
                  {dept.description || "Core organizational team responsible for client deliverables."}
                </p>
              </div>

              <div className="mt-6 pt-4 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80">
                <div className="flex items-center justify-between text-xs text-[#888888] mb-3">
                  <div className="flex items-center gap-1.5">
                    <Users size={13} />
                    <span>{dept._count.employees} employees</span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <FolderKanban size={13} />
                    <span>{totalTasks} tasks ({completedTasks} done)</span>
                  </div>
                </div>

                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    {dept.head ? (
                      <div className="flex items-center gap-1.5">
                        <div className="w-5 h-5 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 text-[9px] flex items-center justify-center font-bold">
                          {dept.head.avatar ? (
                            <img src={dept.head.avatar} alt={dept.head.name} className="w-full h-full object-cover" />
                          ) : (
                            dept.head.name.charAt(0)
                          )}
                        </div>
                        <span className="text-[11px] text-[#202020] dark:text-neutral-300 font-medium">
                          Lead: {dept.head.name}
                        </span>
                      </div>
                    ) : (
                      <span className="text-[11px] text-[#888888] italic">No head assigned</span>
                    )}
                  </div>

                  <span className="text-xs text-[#888888] group-hover:text-[#202020] dark:group-hover:text-white flex items-center gap-1">
                    Details <ArrowRight size={12} />
                  </span>
                </div>
              </div>
            </Link>
          );
        })}
      </div>

      {/* Add Department Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-md bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Create New Department
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Add a specialized business department to your workspace.
            </p>

            {error && (
              <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Department Name *
                </label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Mobile Engineering"
                  className="w-full px-3 py-2 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Description
                </label>
                <textarea
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Responsibilities and domain focus..."
                  className="w-full px-3 py-2 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Department Head / Lead (Optional)
                </label>
                <select
                  value={headId}
                  onChange={(e) => setHeadId(e.target.value)}
                  className="w-full px-3 py-2 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white"
                >
                  <option value="">-- None --</option>
                  {managers.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.email})
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-xs font-medium text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Save Department"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
