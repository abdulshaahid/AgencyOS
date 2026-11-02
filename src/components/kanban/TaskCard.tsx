"use client";

import React from "react";
import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { CheckSquare, Clock, Calendar, CheckCircle2 } from "lucide-react";
import { getPriorityColor, formatDate, formatHours } from "@/lib/utils";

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

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...attributes}
      {...listeners}
      onClick={onClick}
      className="p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] hover:border-[#CCCCCC] dark:hover:border-[#444444] shadow-xs cursor-grab active:cursor-grabbing transition-all select-none group text-xs space-y-2.5"
    >
      {/* Top: Task ID, Priority, Client */}
      <div className="flex items-center justify-between text-[10px]">
        <span className="font-mono text-[#888888] font-medium">{task.taskId}</span>
        <div className="flex items-center gap-1.5">
          <span
            className={`px-1.5 py-0.2 rounded border font-medium uppercase text-[9px] ${getPriorityColor(
              task.priority
            )}`}
          >
            {task.priority}
          </span>
        </div>
      </div>

      {/* Title */}
      <div className="font-medium text-neutral-800 dark:text-neutral-100 group-hover:text-[#2CCB8F] transition-colors leading-snug line-clamp-2">
        {task.title}
      </div>

      {/* Project & Client */}
      <div className="text-[11px] text-[#888888] truncate">
        <span className="font-medium text-neutral-700 dark:text-neutral-300">
          {task.project?.client?.name}
        </span>
        {" • "}
        <span>{task.project?.name}</span>
      </div>

      {/* Metadata Footer: Checklist, Hours, Due date, Assignee Avatars */}
      <div className="pt-2 border-t border-[#EAEAEA]/70 dark:border-[#303030]/70 flex items-center justify-between text-[11px] text-[#888888]">
        <div className="flex items-center gap-2">
          {totalChecks > 0 && (
            <div className="flex items-center gap-1 text-[#888888]">
              <CheckSquare size={12} />
              <span>
                {completedChecks}/{totalChecks}
              </span>
            </div>
          )}

          <div className="flex items-center gap-1 font-mono text-[10px]">
            <Clock size={11} />
            <span>
              {loggedHours}h / {task.estimatedHours || 0}h
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {task.dueDate && (
            <span
              className={`text-[10px] font-mono flex items-center gap-0.5 ${
                isOverdue ? "text-rose-600 font-semibold" : "text-[#888888]"
              }`}
            >
              {formatDate(task.dueDate, "MMM d")}
            </span>
          )}

          {/* Assignees Avatars */}
          <div className="flex -space-x-1.5 overflow-hidden">
            {task.assignments?.slice(0, 3).map((a: any) => (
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
        </div>
      </div>
    </div>
  );
}
