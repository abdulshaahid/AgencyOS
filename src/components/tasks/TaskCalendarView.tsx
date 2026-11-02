"use client";

import React, { useState } from "react";
import {
  format,
  startOfMonth,
  endOfMonth,
  startOfWeek,
  endOfWeek,
  eachDayOfInterval,
  isSameMonth,
  isSameDay,
  addMonths,
  subMonths,
} from "date-fns";
import { ChevronLeft, ChevronRight, Calendar as CalendarIcon, Clock } from "lucide-react";
import { formatDate, getPriorityColor, getStatusColor } from "@/lib/utils";
import { TaskDetailDrawer } from "./TaskDetailDrawer";
import { Role } from "@prisma/client";

interface TaskCalendarViewProps {
  tasks: any[];
  currentUser: {
    id: string;
    role: Role;
  };
}

export function TaskCalendarView({ tasks, currentUser }: TaskCalendarViewProps) {
  const [currentMonth, setCurrentMonth] = useState(new Date("2026-11-01"));
  const [selectedTask, setSelectedTask] = useState<any | null>(null);
  const [viewMode, setViewMode] = useState<"month" | "agenda">("month");

  const monthStart = startOfMonth(currentMonth);
  const monthEnd = endOfMonth(monthStart);
  const startDate = startOfWeek(monthStart, { weekStartsOn: 1 });
  const endDate = endOfWeek(monthEnd, { weekStartsOn: 1 });

  const days = eachDayOfInterval({ start: startDate, end: endDate });

  const getTasksForDay = (day: Date) => {
    return tasks.filter((t) => {
      if (!t.dueDate) return false;
      return isSameDay(new Date(t.dueDate), day);
    });
  };

  return (
    <div className="space-y-4">
      {/* Calendar Header Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#1E1E1E]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1">
            <button
              onClick={() => setCurrentMonth(subMonths(currentMonth, 1))}
              className="p-1.5 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5"
            >
              <ChevronLeft size={16} />
            </button>
            <button
              onClick={() => setCurrentMonth(addMonths(currentMonth, 1))}
              className="p-1.5 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5"
            >
              <ChevronRight size={16} />
            </button>
          </div>

          <h2 className="text-sm font-bold text-[#202020] dark:text-neutral-100">
            {format(currentMonth, "MMMM yyyy")}
          </h2>
        </div>

        <div className="flex items-center gap-1 bg-white dark:bg-[#181818] p-1 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-xs">
          <button
            onClick={() => setViewMode("month")}
            className={`px-3 py-1 rounded-md font-medium transition-colors ${
              viewMode === "month"
                ? "bg-[#202020] text-white dark:bg-white dark:text-[#202020]"
                : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            Month View
          </button>
          <button
            onClick={() => setViewMode("agenda")}
            className={`px-3 py-1 rounded-md font-medium transition-colors ${
              viewMode === "agenda"
                ? "bg-[#202020] text-white dark:bg-white dark:text-[#202020]"
                : "text-[#888888] hover:text-[#202020] dark:hover:text-white"
            }`}
          >
            Agenda View
          </button>
        </div>
      </div>

      {/* Month View Grid */}
      {viewMode === "month" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] overflow-hidden">
          {/* Weekday headers */}
          <div className="grid grid-cols-7 border-b border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#181818] text-center text-[11px] font-semibold text-[#888888] py-2">
            <div>Mon</div>
            <div>Tue</div>
            <div>Wed</div>
            <div>Thu</div>
            <div>Fri</div>
            <div>Sat</div>
            <div>Sun</div>
          </div>

          {/* Days Grid */}
          <div className="grid grid-cols-7 divide-x divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
            {days.map((day) => {
              const dayTasks = getTasksForDay(day);
              const isCurrentMonth = isSameMonth(day, currentMonth);

              return (
                <div
                  key={day.toISOString()}
                  className={`min-h-[105px] p-1.5 flex flex-col justify-between transition-colors ${
                    isCurrentMonth
                      ? "bg-white dark:bg-[#1E1E1E]"
                      : "bg-[#FAFAF9]/60 dark:bg-[#161616]/60 text-[#AAAAAA]"
                  }`}
                >
                  <div className="flex items-center justify-between text-[11px] px-1 font-mono">
                    <span className={isCurrentMonth ? "font-semibold" : "text-[#AAAAAA]"}>
                      {format(day, "d")}
                    </span>
                    {dayTasks.length > 0 && (
                      <span className="text-[9px] px-1 rounded-full bg-black/5 dark:bg-white/10 text-[#888888]">
                        {dayTasks.length}
                      </span>
                    )}
                  </div>

                  {/* Day task chips */}
                  <div className="space-y-1 mt-1 overflow-y-auto max-h-20">
                    {dayTasks.map((t) => (
                      <button
                        key={t.id}
                        onClick={() => setSelectedTask(t)}
                        className="w-full text-left px-1.5 py-0.5 rounded text-[10px] font-medium truncate block bg-blue-50 text-blue-700 dark:bg-blue-950/40 dark:text-blue-300 border border-blue-200 dark:border-blue-900 hover:opacity-85 transition-opacity"
                        title={`${t.taskId}: ${t.title}`}
                      >
                        {t.title}
                      </button>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Agenda View */}
      {viewMode === "agenda" && (
        <div className="rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E] divide-y divide-[#EAEAEA]/80 dark:divide-[#303030]/80">
          {tasks
            .filter((t) => t.dueDate)
            .sort((a, b) => new Date(a.dueDate).getTime() - new Date(b.dueDate).getTime())
            .map((t) => (
              <div
                key={t.id}
                onClick={() => setSelectedTask(t)}
                className="p-4 flex items-center justify-between text-xs hover:bg-black/2 dark:hover:bg-white/2 cursor-pointer transition-colors"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-[10px] text-[#888888]">{t.taskId}</span>
                    <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                      {t.title}
                    </span>
                    <span className={`text-[9px] px-1.5 py-0.2 rounded border font-medium ${getPriorityColor(t.priority)}`}>
                      {t.priority}
                    </span>
                  </div>
                  <div className="text-[11px] text-[#888888]">
                    {t.project?.client?.name} — {t.project?.name}
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span className={`text-[9px] px-2 py-0.5 rounded border uppercase font-semibold ${getStatusColor(t.status)}`}>
                    {t.status.replace("_", " ")}
                  </span>
                  <span className="font-mono text-xs text-[#888888]">
                    Due {formatDate(t.dueDate)}
                  </span>
                </div>
              </div>
            ))}
        </div>
      )}

      {selectedTask && (
        <TaskDetailDrawer
          task={selectedTask}
          currentUserId={currentUser.id}
          currentUserRole={currentUser.role}
          onClose={() => setSelectedTask(null)}
          onTaskUpdated={(updated) => {
            setSelectedTask(updated);
          }}
        />
      )}
    </div>
  );
}
