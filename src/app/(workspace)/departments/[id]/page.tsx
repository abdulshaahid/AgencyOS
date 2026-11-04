import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect, notFound } from "next/navigation";
import { getDepartmentById } from "@/lib/departments/actions";
import Link from "next/link";
import { ArrowLeft, Users, FolderKanban, Clock, CheckCircle2, Network, User } from "lucide-react";
import { formatDate, getPriorityColor, getStatusColor } from "@/lib/utils";

export default async function DepartmentDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { id } = await params;
  const dept = await getDepartmentById(id);
  if (!dept) notFound();

  // Calculate total hours logged by department
  let totalHours = 0;
  for (const emp of dept.employees) {
    for (const log of emp.workLogs) {
      totalHours += log.hours + log.minutes / 60;
    }
  }

  const completedTasks = dept.tasks.filter((t) => t.status === "COMPLETED");
  const activeTasks = dept.tasks.filter((t) => t.status === "IN_PROGRESS" || t.status === "UNDER_REVIEW");

  return (
    <div className="space-y-8">
      {/* Back button */}
      <div>
        <Link
          href="/departments"
          className="inline-flex items-center gap-1.5 text-xs text-[#888888] hover:text-[#202020] dark:hover:text-white transition-colors"
        >
          <ArrowLeft size={13} />
          <span>Back to Departments</span>
        </Link>
      </div>

      {/* Department Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-6 border-b border-[#EAEAEA] dark:border-[#303030]">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl font-bold tracking-tight text-[#202020] dark:text-neutral-100">
              {dept.name}
            </h1>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300">
              {dept.status}
            </span>
          </div>
          <p className="text-xs text-[#666666] dark:text-[#999999] max-w-2xl leading-relaxed">
            {dept.description || "Core organizational team responsible for client deliverables."}
          </p>
        </div>

        {dept.head && (
          <div className="flex items-center gap-2.5 p-2.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E]">
            <div className="w-8 h-8 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xs">
              {dept.head.avatar ? (
                <img src={dept.head.avatar} alt={dept.head.name} className="w-full h-full object-cover" />
              ) : (
                dept.head.name.charAt(0)
              )}
            </div>
            <div>
              <div className="text-[11px] text-[#888888] uppercase tracking-wider">Department Head</div>
              <div className="text-xs font-semibold text-[#202020] dark:text-neutral-200">
                {dept.head.name}
              </div>
            </div>
          </div>
        )}
      </div>

      {/* KPI Stats */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] text-[#888888] uppercase">Team Members</div>
          <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1">
            {dept.employees.length}
          </div>
          <div className="text-[10px] text-[#888888]">Active specialists</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] text-[#888888] uppercase">Active Tasks</div>
          <div className="text-2xl font-bold text-blue-600 dark:text-blue-400 mt-1">
            {activeTasks.length}
          </div>
          <div className="text-[10px] text-[#888888]">In flight</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] text-[#888888] uppercase">Completed Tasks</div>
          <div className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 mt-1">
            {completedTasks.length}
          </div>
          <div className="text-[10px] text-[#888888]">Delivered</div>
        </div>

        <div className="p-4 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
          <div className="text-[11px] text-[#888888] uppercase">Logged Hours</div>
          <div className="text-2xl font-bold text-[#202020] dark:text-neutral-100 mt-1 font-mono">
            {Math.round(totalHours)}h
          </div>
          <div className="text-[10px] text-[#888888]">Total recorded</div>
        </div>
      </div>

      {/* Two columns: Team Members and Active Tasks */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Team Members */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Department Staff ({dept.employees.length})
            </h2>
          </div>
          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {dept.employees.map((emp) => (
              <Link
                key={emp.id}
                href={`/employees/${emp.id}`}
                className="p-3.5 flex items-center justify-between text-xs hover:bg-black/2 dark:hover:bg-white/2 transition-colors group"
              >
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 flex items-center justify-center font-bold text-xs">
                    {emp.user.avatar ? (
                      <img src={emp.user.avatar} alt={emp.user.name} className="w-full h-full object-cover" />
                    ) : (
                      emp.user.name.charAt(0)
                    )}
                  </div>
                  <div>
                    <div className="font-medium text-[#202020] dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors">
                      {emp.user.name}
                    </div>
                    <div className="text-[11px] text-[#888888]">
                      {emp.designation} • <span className="font-mono">{emp.employeeId}</span>
                    </div>
                  </div>
                </div>
                <div className="text-right text-[11px] text-[#888888]">
                  Joined {formatDate(emp.joiningDate, "MMM yyyy")}
                </div>
              </Link>
            ))}
          </div>
        </div>

        {/* Assigned Department Tasks */}
        <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          <div className="px-5 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#202020] dark:text-neutral-100">
              Tasks Assigned to Department ({dept.tasks.length})
            </h2>
          </div>
          <div className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80 max-h-[420px] overflow-y-auto">
            {dept.tasks.map((task) => (
              <div key={task.id} className="p-3.5 text-xs hover:bg-black/2 dark:hover:bg-white/2">
                <div className="flex items-center justify-between mb-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] text-[#888888]">{task.taskId}</span>
                    <span className="font-medium text-neutral-800 dark:text-neutral-200">
                      {task.title}
                    </span>
                  </div>
                  <span className={`text-[9px] uppercase px-1.5 py-0.2 rounded border font-semibold ${getStatusColor(task.status)}`}>
                    {task.status.replace("_", " ")}
                  </span>
                </div>
                <div className="text-[11px] text-[#888888] flex items-center gap-2">
                  <span>Client: {task.project?.client?.name}</span>
                  <span>•</span>
                  <span>Project: {task.project?.name}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

