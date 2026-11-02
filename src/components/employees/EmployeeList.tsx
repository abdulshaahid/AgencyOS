"use client";

import React, { useState, useMemo } from "react";
import Link from "next/link";
import {
  Users,
  Search,
  Filter,
  Plus,
  ArrowUpDown,
  Mail,
  Phone,
  Briefcase,
  ExternalLink,
  ChevronRight,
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
  const [showAddModal, setShowAddModal] = useState(false);

  // Form states
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [designation, setDesignation] = useState("");
  const [departmentId, setDepartmentId] = useState("");
  const [role, setRole] = useState<Role>(Role.EMPLOYEE);
  const [employmentStatus, setEmploymentStatus] = useState<EmploymentStatus>(EmploymentStatus.FULL_TIME);
  const [reportingManagerId, setReportingManagerId] = useState("");
  const [hourlyRate, setHourlyRate] = useState("50");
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
    <div className="space-y-6">
      {/* Page Title & Add Button */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
            Employees & Team Directory
          </h1>
          <p className="text-xs text-[#888888] mt-1">
            Company personnel, departmental assignments, and reporting hierarchies.
          </p>
        </div>

        {isAdmin && (
          <button
            onClick={() => setShowAddModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
          >
            <Plus size={14} />
            <span>Add Employee</span>
          </button>
        )}
      </div>

      {/* Filter and Search Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E]">
        <div className="relative flex-1">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search by name, email, designation, or ID..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
          />
          <Search className="absolute left-2.5 top-2 text-[#888888]" size={14} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Department Filter */}
          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
          >
            <option value="ALL">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>

          {/* Role Filter */}
          <select
            value={roleFilter}
            onChange={(e) => setRoleFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
          >
            <option value="ALL">All Roles</option>
            <option value="ADMIN">Admin</option>
            <option value="MANAGER">Manager</option>
            <option value="EMPLOYEE">Employee</option>
          </select>

          {/* Status Filter */}
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
          >
            <option value="ALL">All Statuses</option>
            <option value="FULL_TIME">Full Time</option>
            <option value="PART_TIME">Part Time</option>
            <option value="CONTRACT">Contract</option>
            <option value="INTERN">Intern</option>
          </select>
        </div>
      </div>

      {/* Notion-style Database Table */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase tracking-wider text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Employee</th>
                <th className="py-2.5 px-3 font-medium">Employee ID</th>
                <th className="py-2.5 px-3 font-medium">Department</th>
                <th className="py-2.5 px-3 font-medium">Designation</th>
                <th className="py-2.5 px-3 font-medium">Role</th>
                <th className="py-2.5 px-3 font-medium">Reporting To</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-4 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {filteredEmployees.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-8 text-center text-xs text-[#888888]">
                    No employees found matching the filters.
                  </td>
                </tr>
              ) : (
                filteredEmployees.map((emp) => (
                  <tr
                    key={emp.id}
                    className="hover:bg-black/2 dark:hover:bg-white/2 transition-colors group"
                  >
                    <td className="py-3 px-4">
                      <div className="flex items-center gap-2.5">
                        <div className="w-7 h-7 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xs flex-shrink-0">
                          {emp.user.avatar ? (
                            <img src={emp.user.avatar} alt={emp.user.name} className="w-full h-full object-cover" />
                          ) : (
                            emp.user.name.charAt(0)
                          )}
                        </div>
                        <div>
                          <Link
                            href={`/employees/${emp.id}`}
                            className="font-semibold text-[#202020] dark:text-neutral-100 hover:text-[#2CCB8F] transition-colors"
                          >
                            {emp.user.name}
                          </Link>
                          <div className="text-[11px] text-[#888888]">{emp.user.email}</div>
                        </div>
                      </div>
                    </td>

                    <td className="py-3 px-3 font-mono text-[#888888]">
                      {emp.employeeId}
                    </td>

                    <td className="py-3 px-3 text-[#202020] dark:text-neutral-200">
                      {emp.department?.name || "Unassigned"}
                    </td>

                    <td className="py-3 px-3 text-[#202020] dark:text-neutral-200">
                      {emp.designation}
                    </td>

                    <td className="py-3 px-3">
                      <span
                        className={`text-[9px] uppercase px-1.5 py-0.5 rounded font-semibold ${
                          emp.user.role === Role.ADMIN
                            ? "bg-purple-100 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300"
                            : emp.user.role === Role.MANAGER
                            ? "bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300"
                            : "bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300"
                        }`}
                      >
                        {emp.user.role}
                      </span>
                    </td>

                    <td className="py-3 px-3 text-[#888888]">
                      {emp.reportingManager?.user?.name || "—"}
                    </td>

                    <td className="py-3 px-3">
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#FAFAF9] dark:bg-[#252525] border border-[#EAEAEA] dark:border-[#333333] text-neutral-600 dark:text-neutral-300">
                        {emp.employmentStatus.replace("_", " ")}
                      </span>
                    </td>

                    <td className="py-3 px-4 text-right">
                      <Link
                        href={`/employees/${emp.id}`}
                        className="inline-flex items-center gap-1 text-[11px] text-[#888888] hover:text-[#202020] dark:hover:text-white"
                      >
                        <span>Profile</span>
                        <ChevronRight size={12} />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Employee Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 max-h-[90vh] overflow-y-auto">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Add New Employee
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Create an employee account. A unique employee ID will be generated automatically.
            </p>

            {error && (
              <div className="p-2.5 rounded-md bg-red-50 text-red-700 border border-red-200 text-xs mb-3">
                {error}
              </div>
            )}

            <form onSubmit={handleCreateEmployee} className="space-y-3.5">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Full Name *
                  </label>
                  <input
                    type="text"
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="e.g. Jessica Taylor"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Work Email *
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@agencyos.internal"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Phone Number
                  </label>
                  <input
                    type="text"
                    value={phone}
                    onChange={(e) => setPhone(e.target.value)}
                    placeholder="+1 (555) 000-0000"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Designation *
                  </label>
                  <input
                    type="text"
                    required
                    value={designation}
                    onChange={(e) => setDesignation(e.target.value)}
                    placeholder="e.g. Cloud Architect"
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Department
                  </label>
                  <select
                    value={departmentId}
                    onChange={(e) => setDepartmentId(e.target.value)}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value="">-- Select Department --</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Role
                  </label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as Role)}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value={Role.EMPLOYEE}>Employee</option>
                    <option value={Role.MANAGER}>Manager</option>
                    <option value={Role.ADMIN}>Administrator</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Employment Type
                  </label>
                  <select
                    value={employmentStatus}
                    onChange={(e) => setEmploymentStatus(e.target.value as EmploymentStatus)}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value={EmploymentStatus.FULL_TIME}>Full Time</option>
                    <option value={EmploymentStatus.PART_TIME}>Part Time</option>
                    <option value={EmploymentStatus.CONTRACT}>Contract</option>
                    <option value={EmploymentStatus.INTERN}>Intern</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Reporting Manager
                  </label>
                  <select
                    value={reportingManagerId}
                    onChange={(e) => setReportingManagerId(e.target.value)}
                    className="w-full px-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value="">-- None / Direct to Founder --</option>
                    {managers.map((m) => (
                      <option key={m.id} value={m.employeeProfile?.id}>
                        {m.name} ({m.role})
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="p-2.5 rounded-lg bg-[#FAFAF9] dark:bg-[#191919] border border-[#EAEAEA] dark:border-[#333333] text-[11px] text-[#888888]">
                Note: Initial account password will be set to <code className="font-mono">password123</code>. The employee can change it upon logging in.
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
                  {loading ? "Creating..." : "Add Employee"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
