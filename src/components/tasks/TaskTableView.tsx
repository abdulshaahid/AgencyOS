"use client";

import React, { useState, useMemo } from "react";
import { Search, ChevronRight, Clock, AlertCircle } from "lucide-react";
import { formatDate, getPriorityColor, getStatusColor } from "@/lib/utils";
import { TaskDetailDrawer } from "./TaskDetailDrawer";
import { Role } from "@prisma/client";

interface TaskTableViewProps {
  tasks: any[];
  currentUser: {
    id: string;
    role: Role;
  };
}

export function TaskTableView({ tasks: initialTasks, currentUser }: TaskTableViewProps) {
  const [tasks, setTasks] = useState(initialTasks);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [selectedTask, setSelectedTask] = useState<any | null>(null);

  const filtered = useMemo(() => {
    return tasks.filter((t) => {
      const matchSearch =
        t.title.toLowerCase().includes(search.toLowerCase()) ||
        t.taskId.toLowerCase().includes(search.toLowerCase()) ||
        t.project?.name.toLowerCase().includes(search.toLowerCase()) ||
        t.project?.client?.name.toLowerCase().includes(search.toLowerCase());

      const matchStatus = statusFilter === "ALL" || t.status === statusFilter;
      const matchPriority = priorityFilter === "ALL" || t.priority === priorityFilter;

      return matchSearch && matchStatus && matchPriority;
    });
  }, [tasks, search, statusFilter, priorityFilter]);

  return (
    <div className="space-y-4">
      {/* Search and Filters */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E]">
        <div className="relative flex-1">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search table by task ID, title, or client..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
          />
          <Search className="absolute left-2.5 top-2 text-[#888888]" size={14} />
        </div>

        <div className="flex items-center gap-2">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
          >
            <option value="ALL">All Statuses</option>
            <option value="BACKLOG">Backlog</option>
            <option value="ASSIGNED">Assigned</option>
            <option value="IN_PROGRESS">In Progress</option>
            <option value="UNDER_REVIEW">Under Review</option>
            <option value="REVISION_REQUIRED">Revision Required</option>
            <option value="COMPLETED">Completed</option>
          </select>

          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-md border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
          >
            <option value="ALL">All Priorities</option>
            <option value="LOW">Low</option>
            <option value="MEDIUM">Medium</option>
            <option value="HIGH">High</option>
            <option value="URGENT">Urgent</option>
          </select>
        </div>
      </div>

      {/* Notion Database Table */}
      <div className="rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#FAFAF9] dark:bg-[#171717] text-[#888888] uppercase tracking-wider text-[10px] border-b border-[#EAEAEA] dark:border-[#303030]">
              <tr>
                <th className="py-2.5 px-4 font-medium">Task</th>
                <th className="py-2.5 px-3 font-medium">Project / Client</th>
                <th className="py-2.5 px-3 font-medium">Priority</th>
                <th className="py-2.5 px-3 font-medium">Status</th>
                <th className="py-2.5 px-3 font-medium">Assignees</th>
                <th className="py-2.5 px-3 font-medium font-mono text-center">Hours</th>
                <th className="py-2.5 px-4 font-medium text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-8 text-center text-xs text-[#888888]">
                    No tasks found matching criteria.
                  </td>
                </tr>
              ) : (
                filtered.map((task) => {
                  let totalLoggedMinutes = 0;
                  for (const log of task.workLogs || []) {
                    totalLoggedMinutes += log.hours * 60 + log.minutes;
                  }
                  const loggedHours = Math.round((totalLoggedMinutes / 60) * 10) / 10;
                  const isOverdue =
                    task.dueDate &&
                    new Date(task.dueDate) < new Date() &&
                    task.status !== "COMPLETED";

                  return (
                    <tr
                      key={task.id}
                      onClick={() => setSelectedTask(task)}
                      className="hover:bg-black/2 dark:hover:bg-white/2 cursor-pointer transition-colors group"
                    >
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[10px] text-[#888888]">
                            {task.taskId}
                          </span>
                          <span className="font-medium text-neutral-800 dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors">
                            {task.title}
                          </span>
                        </div>
                      </td>

                      <td className="py-3 px-3 text-[#666666] dark:text-[#999999]">
                        <div>{task.project?.name}</div>
                        <div className="text-[10px] text-[#888888]">
                          {task.project?.client?.name}
                        </div>
                      </td>

                      <td className="py-3 px-3">
                        <span
                          className={`text-[9px] px-1.5 py-0.2 rounded border font-medium uppercase ${getPriorityColor(
                            task.priority
                          )}`}
                        >
                          {task.priority}
                        </span>
                      </td>

                      <td className="py-3 px-3">
                        <span
                          className={`text-[9px] px-1.5 py-0.2 rounded border font-semibold uppercase ${getStatusColor(
                            task.status
                          )}`}
                        >
                          {task.status.replace("_", " ")}
                        </span>
                      </td>

                      <td className="py-3 px-3">
                        <div className="flex -space-x-1.5 overflow-hidden">
                          {task.assignments?.map((a: any) => (
                            <div
                              key={a.employeeId}
                              title={a.employee?.user?.name}
                              className="w-5 h-5 rounded-full overflow-hidden bg-neutral-200 dark:bg-neutral-800 border border-white dark:border-[#202020] text-[9px] flex items-center justify-center font-bold"
                            >
                              {a.employee?.user?.avatar ? (
                                <img
                                  src={a.employee.user.avatar}
                                  alt={a.employee.user.name}
                                  className="w-full h-full object-cover"
                                />
                              ) : (
                                a.employee?.user?.name?.charAt(0) || "U"
                              )}
                            </div>
                          ))}
                        </div>
                      </td>

                      <td className="py-3 px-3 text-center font-mono text-[11px] text-[#888888]">
                        <span className="text-[#2CCB8F] font-semibold">{loggedHours}h</span>
                        <span> / </span>
                        <span>{task.estimatedHours || 0}h</span>
                      </td>

                      <td className="py-3 px-4 text-right">
                        <span
                          className={`font-mono text-[11px] ${
                            isOverdue ? "text-rose-600 font-semibold" : "text-[#888888]"
                          }`}
                        >
                          {formatDate(task.dueDate)}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {selectedTask && (
        <TaskDetailDrawer
          task={selectedTask}
          currentUserId={currentUser.id}
          currentUserRole={currentUser.role}
          onClose={() => setSelectedTask(null)}
          onTaskUpdated={(updated) => {
            setTasks((prev) => prev.map((t) => (t.id === updated.id ? updated : t)));
            setSelectedTask(updated);
          }}
        />
      )}
    </div>
  );
}
