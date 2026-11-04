"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import {
  Users,
  Search,
  Filter,
  Plus,
  Table,
  FolderKanban,
  List,
  ChevronDown,
  Edit2,
  Trash2,
  MoreHorizontal,
} from "lucide-react";
import { formatDate } from "@/lib/utils";
import { Role, EmploymentStatus } from "@prisma/client";
import { createEmployeeAction } from "@/lib/employees/actions";

interface EmployeeListProps {
  employees: any[];
  departments: any[];
  managers: any[];
  isAdmin: boolean;
}

export function EmployeeList({
  employees: initialEmployees,
  departments,
  managers,
  isAdmin,
}: EmployeeListProps) {
  const [employees, setEmployees] = useState(initialEmployees);
  const [search, setSearch] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("ALL");
  const [roleFilter, setRoleFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [viewMode, setViewMode] = useState<"table" | "board" | "list">("table");
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  // Add Employee Modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [designation, setDesignation] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [role, setRole] = useState<Role>(Role.EMPLOYEE);
  const [employmentStatus, setEmploymentStatus] = useState<EmploymentStatus>(EmploymentStatus.FULL_TIME);
  const [reportingManagerId, setReportingManagerId] = useState("");
  const [hourlyRate, setHourlyRate] = useState("65");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const filteredEmployees = useMemo(() => {
    return employees.filter((emp) => {
      const matchSearch =
        emp.user.name.toLowerCase().includes(search.toLowerCase()) ||
        emp.user.email.toLowerCase().includes(search.toLowerCase()) ||
        emp.employeeId.toLowerCase().includes(search.toLowerCase()) ||
        emp.designation.toLowerCase().includes(search.toLowerCase());

      const matchDept = departmentFilter === "ALL" || emp.departmentId === departmentFilter;
      const matchRole = roleFilter === "ALL" || emp.user.role === roleFilter;
      const matchStatus = statusFilter === "ALL" || emp.employmentStatus === statusFilter;

      return matchSearch && matchDept && matchRole && matchStatus;
    });
  }, [employees, search, departmentFilter, roleFilter, statusFilter]);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((i) => i !== id) : [...prev, id]
    );
  };

  const handleCreateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);

    const formData = new FormData();
    formData.append("name", name);
    formData.append("email", email);
    formData.append("phone", phone);
    formData.append("designation", designation);
    if (departmentId) formData.append("departmentId", departmentId);
    formData.append("role", role);
    formData.append("employmentStatus", employmentStatus);
    if (reportingManagerId) formData.append("reportingManagerId", reportingManagerId);
    formData.append("hourlyRate", hourlyRate);

    const res = await createEmployeeAction(formData);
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
    <div className="space-y-6 max-w-7xl">
      {/* Title Header (from Image 4: "User management 74") */}
      <div>
        <div className="flex items-center gap-2.5">
          <h1 className="text-2xl font-bold tracking-tight text-white">
            User management
          </h1>
          <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-white/[0.08] text-[#a1a1aa] font-medium">
            {filteredEmployees.length}
          </span>
        </div>
        <p className="text-xs text-[#71717a] mt-1">
          Manage your team members and their account permissions here.
        </p>
      </div>

      {/* Control Bar 1: Views & Search (from Image 4) */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        {/* View Switcher Pills: Table | Board | List */}
        <div className="flex items-center bg-[#141416] p-1 rounded-lg border border-white/[0.04] text-xs">
          <button
            onClick={() => setViewMode("table")}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-md transition-colors ${
              viewMode === "table"
                ? "bg-[#222226] text-white font-medium"
                : "text-[#71717a] hover:text-white"
            }`}
          >
            <Table size={13} />
            <span>Table</span>
          </button>
          <button
            onClick={() => setViewMode("board")}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-md transition-colors ${
              viewMode === "board"
                ? "bg-[#222226] text-white font-medium"
                : "text-[#71717a] hover:text-white"
            }`}
          >
            <FolderKanban size={13} />
            <span>Board</span>
          </button>
          <button
            onClick={() => setViewMode("list")}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-md transition-colors ${
              viewMode === "list"
                ? "bg-[#222226] text-white font-medium"
                : "text-[#71717a] hover:text-white"
            }`}
          >
            <List size={13} />
            <span>List</span>
          </button>
        </div>

        {/* Right Search Input */}
        <div className="flex items-center gap-2">
          <div className="relative">
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search"
              className="w-48 sm:w-64 pl-8 pr-3 py-1.5 text-xs rounded-lg bg-[#141416] border border-white/[0.04] text-white focus:outline-none placeholder:text-[#52525b]"
            />
            <Search size={13} className="absolute left-2.5 top-2 text-[#71717a]" />
          </div>

          {isAdmin && (
            <button
              onClick={() => setShowAddModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-black text-xs font-medium hover:bg-neutral-200 transition-colors shadow-xs"
            >
              <Plus size={13} />
              <span>Add Member</span>
            </button>
          )}
        </div>
      </div>

      {/* Control Bar 2: Filters Row (from Image 4: Role v, 2F Auth v, + Add filter) */}
      <div className="flex items-center gap-2 flex-wrap text-xs">
        {/* Role Filter */}
        <div className="relative">
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="appearance-none pl-3 pr-7 py-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs text-[#a1a1aa] hover:text-white focus:outline-none cursor-pointer"
          >
            <option value="ALL">Role: All</option>
            <option value="ADMIN">Role: Admin</option>
            <option value="MANAGER">Role: Manager</option>
            <option value="EMPLOYEE">Role: Employee</option>
          </select>
          <ChevronDown size={12} className="absolute right-2 top-2 text-[#71717a] pointer-events-none" />
        </div>

        {/* Department Filter */}
        <div className="relative">
          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="appearance-none pl-3 pr-7 py-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs text-[#a1a1aa] hover:text-white focus:outline-none cursor-pointer"
          >
            <option value="ALL">Department: All</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
          <ChevronDown size={12} className="absolute right-2 top-2 text-[#71717a] pointer-events-none" />
        </div>

        {/* Status Filter */}
        <div className="relative">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="appearance-none pl-3 pr-7 py-1 rounded-lg bg-[#141416] border border-white/[0.04] text-xs text-[#a1a1aa] hover:text-white focus:outline-none cursor-pointer"
          >
            <option value="ALL">Status: All</option>
            <option value="FULL_TIME">Full Time</option>
            <option value="PART_TIME">Part Time</option>
            <option value="CONTRACT">Contract</option>
            <option value="INTERN">Intern</option>
          </select>
          <ChevronDown size={12} className="absolute right-2 top-2 text-[#71717a] pointer-events-none" />
        </div>

        <button className="px-2.5 py-1 text-xs text-[#71717a] hover:text-white transition-colors">
          + Add filter
        </button>
      </div>

      {/* Production-Level Borderless Table (Recreated from Image 4) */}
      <div className="rounded-xl bg-[#141416] border border-white/[0.04] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="text-[#71717a] text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-3 w-8">
                  <input
                    type="checkbox"
                    checked={
                      selectedIds.length > 0 &&
                      selectedIds.length === filteredEmployees.length
                    }
                    onChange={() => {
                      if (selectedIds.length === filteredEmployees.length) {
                        setSelectedIds([]);
                      } else {
                        setSelectedIds(filteredEmployees.map((e) => e.id));
                      }
                    }}
                    className="rounded-xs bg-[#222226] border-0 text-white cursor-pointer"
                  />
                </th>
                <th className="py-3 px-3 font-normal">Full name</th>
                <th className="py-3 px-3 font-normal">@ Email</th>
                <th className="py-3 px-3 font-normal">Role</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-4 font-normal text-right">Joined</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.02]">
              {filteredEmployees.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-8 text-center text-xs text-[#71717a]">
                    No members found matching the filter.
                  </td>
                </tr>
              ) : (
                filteredEmployees.map((emp) => {
                  const isSelected = selectedIds.includes(emp.id);
                  const isActive = emp.user.status === "ACTIVE";

                  return (
                    <tr
                      key={emp.id}
                      className={`transition-colors ${
                        isSelected ? "bg-white/[0.02]" : "hover:bg-white/[0.015]"
                      }`}
                    >
                      <td className="py-3 px-3">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={() => toggleSelect(emp.id)}
                          className="rounded-xs bg-[#222226] border-0 text-white cursor-pointer"
                        />
                      </td>

                      <td className="py-3 px-3">
                        <Link
                          href={`/employees/${emp.id}`}
                          className="flex items-center gap-2.5 group"
                        >
                          <div className="w-7 h-7 rounded-full overflow-hidden bg-[#222226] flex items-center justify-center font-bold text-xs text-white flex-shrink-0">
                            {emp.user.avatar ? (
                              <img
                                src={emp.user.avatar}
                                alt={emp.user.name}
                                className="w-full h-full object-cover"
                              />
                            ) : (
                              emp.user.name.charAt(0)
                            )}
                          </div>
                          <span className="font-medium text-white group-hover:text-[#34d399] transition-colors">
                            {emp.user.name}
                          </span>
                        </Link>
                      </td>

                      <td className="py-3 px-3 text-[#a1a1aa] font-mono">
                        {emp.user.email}
                      </td>

                      <td className="py-3 px-3 text-white">
                        {emp.designation}
                      </td>

                      <td className="py-3 px-3">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-medium ${
                            isActive
                              ? "bg-[#34d399]/10 text-[#34d399]"
                              : "bg-[#f87171]/10 text-[#f87171]"
                          }`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${
                              isActive ? "bg-[#34d399]" : "bg-[#f87171]"
                            }`}
                          />
                          <span>{isActive ? "Active" : "Inactive"}</span>
                        </span>
                      </td>

                      <td className="py-3 px-4 text-right text-[#71717a] font-mono">
                        {formatDate(emp.joiningDate, "dd MMM yyyy")}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Employee Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#18181b] rounded-2xl border border-white/[0.08] shadow-2xl p-6 text-xs text-white max-h-[90vh] overflow-y-auto">
            <h2 className="text-base font-semibold text-white mb-1">
              Add New Team Member
            </h2>
            <p className="text-xs text-[#71717a] mb-4">
              Create an account with role-based access. Employee ID is auto-assigned.
            </p>

            {error && (
              <div className="p-2.5 rounded-lg bg-rose-500/10 border border-rose-500/20 text-xs text-rose-400 mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleCreateEmployee} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Full Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Liam Smith"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Work Email *
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@agencyos.internal"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Role / Title *
                  </label>
                  <input
                    type="text"
                    required
                    value={designation}
                    onChange={(e) => setDesignation(e.target.value)}
                    placeholder="e.g. Product Owner"
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Department
                  </label>
                  <select
                    value={departmentId}
                    onChange={(e) => setDepartmentId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  >
                    <option value="">-- Unassigned --</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Access Permission Level
                  </label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as Role)}
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  >
                    <option value={Role.EMPLOYEE}>Employee</option>
                    <option value={Role.MANAGER}>Manager</option>
                    <option value={Role.ADMIN}>Administrator</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#a1a1aa] mb-1">
                    Employment Type
                  </label>
                  <select
                    value={employmentStatus}
                    onChange={(e) => setEmploymentStatus(e.target.value as EmploymentStatus)}
                    className="w-full px-3 py-2 rounded-lg bg-[#141416] border border-white/[0.06] text-white focus:outline-none"
                  >
                    <option value={EmploymentStatus.FULL_TIME}>Full Time</option>
                    <option value={EmploymentStatus.PART_TIME}>Part Time</option>
                    <option value={EmploymentStatus.CONTRACT}>Contract</option>
                    <option value={EmploymentStatus.INTERN}>Intern</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-[#a1a1aa] hover:text-white"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="px-4 py-1.5 rounded-lg bg-white text-black font-medium hover:bg-neutral-200 disabled:opacity-50"
                >
                  {loading ? "Creating..." : "Save Member"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
