"use client";

import React from "react";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { CheckSquare, Clock, AlertCircle } from "lucide-react";
import { formatDate } from "@/lib/utils";

interface TaskCardProps {
  task: any;
  onClick: () => void;
}

export function TaskCard({ task, onClick }: TaskCardProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: task.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.35 : 1,
  };

  // Check checklist progress
  const totalChecks = task.checklist?.length || 0;
  const completedChecks = task.checklist?.filter((c: any) => c.isCompleted).length || 0;

  // Calculate actual hours from workLogs
  let totalLoggedMinutes = 0;
  for (const log of task.workLogs || []) {
    totalLoggedMinutes += log.hours * 60 + log.minutes;
  }
  const loggedHours = Math.round((totalLoggedMinutes / 60) * 10) / 10;

  const isOverdue =
    task.dueDate &&
    new Date(task.dueDate) < new Date() &&
    task.status !== "COMPLETED";

  // Priority color styling (flat, zero glow, matte)
  const priorityBadgeStyle =
    task.priority === "URGENT"
      ? "text-rose-400 bg-rose-500/10"
      : task.priority === "HIGH"
      ? "text-amber-400 bg-amber-500/10"
      : task.priority === "MEDIUM"
      ? "text-blue-400 bg-blue-500/10"
      : "text-zinc-400 bg-zinc-800/60";

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...attributes}
      {...listeners}
      onClick={onClick}
      className="p-3.5 rounded-xl border border-white/[0.04] bg-[#161619] hover:bg-[#1c1c21] transition-all cursor-grab active:cursor-grabbing select-none group text-xs space-y-2.5"
    >
      {/* Top row: Task ID & Priority */}
      <div className="flex items-center justify-between text-[11px]">
        <span className="font-mono text-zinc-500 group-hover:text-zinc-400 font-medium tracking-tight">
          {task.taskId}
        </span>
        <span className={`px-2 py-0.5 rounded text-[10px] font-medium tracking-wide uppercase ${priorityBadgeStyle}`}>
          {task.priority}
        </span>
      </div>

      {/* Title */}
      <div className="font-medium text-white/90 group-hover:text-white transition-colors leading-snug line-clamp-2 text-[13px]">
        {task.title}
      </div>

      {/* Project & Client */}
      <div className="text-[11px] text-zinc-400 truncate flex items-center gap-1.5">
        <span className="font-medium text-zinc-300">
          {task.project?.client?.name}
        </span>
        <span className="text-zinc-600">•</span>
        <span className="text-zinc-400 truncate">{task.project?.name}</span>
      </div>

      {/* Metadata Footer: Checklist, Hours, Due date, Assignee Avatars */}
      <div className="pt-2.5 border-t border-white/[0.04] flex items-center justify-between text-[11px] text-zinc-400">
        <div className="flex items-center gap-2.5">
          {totalChecks > 0 && (
            <div className="flex items-center gap-1 text-zinc-400">
              <CheckSquare size={12} className="text-zinc-500" />
              <span>
                {completedChecks}/{totalChecks}
              </span>
            </div>
          )}

          <div className="flex items-center gap-1 font-mono text-[11px] text-zinc-400">
            <Clock size={11} className="text-zinc-500" />
            <span>
              {loggedHours}h / {task.estimatedHours || 0}h
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {task.dueDate && (
            <span
              className={`text-[10px] font-mono flex items-center gap-1 ${
                isOverdue ? "text-rose-400 font-medium" : "text-zinc-400"
              }`}
            >
              {isOverdue && <AlertCircle size={10} />}
              {formatDate(task.dueDate, "MMM d")}
            </span>
          )}

          {/* Assignees Avatars Stack */}
          <div className="flex -space-x-1.5 overflow-hidden">
            {task.assignments?.slice(0, 3).map((a: any) => (
              <div
                key={a.employeeId}
                title={a.employee?.user?.name}
                className="w-5 h-5 rounded-full overflow-hidden bg-zinc-800 border border-[#161619] text-[9px] flex items-center justify-center font-bold text-zinc-300"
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
        </div>
      </div>
    </div>
  );
}
