"use client";

import React, { useState, useMemo } from "react";
import { Search, ChevronRight, Clock, AlertCircle, Filter, Calendar, Layers } from "lucide-react";
import { formatDate } from "@/lib/utils";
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

  // Total hours across filtered tasks
  const totalEstimatedHours = filtered.reduce((acc, t) => acc + (t.estimatedHours || 0), 0);

  return (
    <div className="space-y-4">
      {/* Filters bar styled exactly like Image 2 Notion filter bar */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 p-2.5 rounded-xl bg-[#141416] border border-white/[0.04]">
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs text-zinc-500 font-medium px-2">
            <Filter size={13} />
            <span>Filters:</span>
          </div>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1 text-xs rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-zinc-300 focus:outline-none"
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
            className="px-2.5 py-1 text-xs rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-zinc-300 focus:outline-none"
          >
            <option value="ALL">All Priorities</option>
            <option value="LOW">Low</option>
            <option value="MEDIUM">Medium</option>
            <option value="HIGH">High</option>
            <option value="URGENT">Urgent</option>
          </select>
        </div>

        <div className="relative w-full sm:w-64">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search tasks..."
            className="w-full pl-8 pr-3 py-1.5 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.04] text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/20"
          />
          <Search className="absolute left-2.5 top-2 text-zinc-500" size={13} />
        </div>
      </div>

      {/* Notion Database Table (Borderless, Image 2 style) */}
      <div className="rounded-xl bg-[#141416] border border-white/[0.04] overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-[#111113] text-zinc-400 text-[11px] border-b border-white/[0.04]">
              <tr>
                <th className="py-3 px-4 font-normal">Task ID & Title</th>
                <th className="py-3 px-3 font-normal">Project & Client</th>
                <th className="py-3 px-3 font-normal">Priority</th>
                <th className="py-3 px-3 font-normal">Status</th>
                <th className="py-3 px-3 font-normal">Team</th>
                <th className="py-3 px-3 font-normal font-mono text-center">Hours</th>
                <th className="py-3 px-4 font-normal text-right">Due Date</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/[0.03]">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-zinc-500">
                    No tasks found matching filter criteria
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
                      className="hover:bg-white/[0.02] cursor-pointer transition-colors group"
                    >
                      {/* Task ID and Title */}
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-[11px] text-zinc-500 group-hover:text-zinc-400">
                            {task.taskId}
                          </span>
                          <span className="font-medium text-white/90 group-hover:text-white line-clamp-1 max-w-xs">
                            {task.title}
                          </span>
                        </div>
                      </td>

                      {/* Project and Client */}
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5 text-zinc-400 truncate max-w-[200px]">
                          <span className="text-zinc-300 font-medium">{task.project?.client?.name}</span>
                          <span className="text-zinc-600">•</span>
                          <span className="truncate">{task.project?.name}</span>
                        </div>
                      </td>

                      {/* Priority */}
                      <td className="py-3 px-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-medium tracking-wide uppercase ${
                            task.priority === "URGENT"
                              ? "text-rose-400 bg-rose-500/10"
                              : task.priority === "HIGH"
                              ? "text-amber-400 bg-amber-500/10"
                              : task.priority === "MEDIUM"
                              ? "text-blue-400 bg-blue-500/10"
                              : "text-zinc-400 bg-zinc-800/60"
                          }`}
                        >
                          {task.priority}
                        </span>
                      </td>

                      {/* Status with dot */}
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5">
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${
                              task.status === "COMPLETED"
                                ? "bg-emerald-400"
                                : task.status === "IN_PROGRESS"
                                ? "bg-blue-400"
                                : task.status === "UNDER_REVIEW"
                                ? "bg-purple-400"
                                : task.status === "REVISION_REQUIRED"
                                ? "bg-amber-400"
                                : "bg-zinc-500"
                            }`}
                          />
                          <span className="text-zinc-300 text-[11px]">
                            {task.status.replace("_", " ")}
                          </span>
                        </div>
                      </td>

                      {/* Assignees stack */}
                      <td className="py-3 px-3">
                        <div className="flex -space-x-1.5 overflow-hidden">
                          {task.assignments?.slice(0, 3).map((a: any) => (
                            <div
                              key={a.employeeId}
                              title={a.employee?.user?.name}
                              className="w-5 h-5 rounded-full overflow-hidden bg-zinc-800 border border-[#141416] text-[9px] flex items-center justify-center font-bold text-zinc-300"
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

                      {/* Hours */}
                      <td className="py-3 px-3 font-mono text-center text-zinc-400">
                        <span className="text-emerald-400 font-medium">{loggedHours}h</span>
                        <span className="text-zinc-600"> / </span>
                        <span>{task.estimatedHours || 0}h</span>
                      </td>

                      {/* Due date */}
                      <td className="py-3 px-4 text-right">
                        {task.dueDate ? (
                          <span
                            className={`font-mono text-[11px] ${
                              isOverdue ? "text-rose-400 font-medium" : "text-zinc-400"
                            }`}
                          >
                            {formatDate(task.dueDate, "MMM d, yyyy")}
                          </span>
                        ) : (
                          <span className="text-zinc-600">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Bottom summary bar (exact match to Image 2 footer) */}
        <div className="px-4 py-2.5 bg-[#111113] border-t border-white/[0.04] flex items-center justify-between text-[11px] text-zinc-500 font-mono">
          <div>
            Total: <span className="text-zinc-300 font-medium">{filtered.length} tasks</span>
          </div>
          <div className="flex items-center gap-6">
            <div>
              Active: <span className="text-zinc-300 font-medium">{filtered.filter((t) => t.status === "IN_PROGRESS").length}</span>
            </div>
            <div>
              Review: <span className="text-zinc-300 font-medium">{filtered.filter((t) => t.status === "UNDER_REVIEW").length}</span>
            </div>
            <div>
              Sum: <span className="text-zinc-300 font-medium">{totalEstimatedHours}h est</span>
            </div>
          </div>
        </div>
      </div>

      {/* Task Detail Contextual Drawer */}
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
