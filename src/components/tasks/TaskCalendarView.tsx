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
import { formatDate } from "@/lib/utils";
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
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-2.5 rounded-xl bg-[#141416] border border-white/[0.04]">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1">
            <button
              onClick={() => setCurrentMonth(subMonths(currentMonth, 1))}
              className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
            >
              <ChevronLeft size={16} />
            </button>
            <button
              onClick={() => setCurrentMonth(addMonths(currentMonth, 1))}
              className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
            >
              <ChevronRight size={16} />
            </button>
          </div>

          <h2 className="text-sm font-medium text-white">
            {format(currentMonth, "MMMM yyyy")}
          </h2>
        </div>

        {/* View Switcher Pill */}
        <div className="flex items-center gap-1 bg-[#0c0c0e] p-1 rounded-lg border border-white/[0.04] text-xs">
          <button
            onClick={() => setViewMode("month")}
            className={`px-3 py-1 rounded-md font-medium transition-colors ${
              viewMode === "month"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-white"
            }`}
          >
            Month View
          </button>
          <button
            onClick={() => setViewMode("agenda")}
            className={`px-3 py-1 rounded-md font-medium transition-colors ${
              viewMode === "agenda"
                ? "bg-[#222226] text-white"
                : "text-zinc-500 hover:text-white"
            }`}
          >
            Agenda View
          </button>
        </div>
      </div>

      {/* Month View Grid */}
      {viewMode === "month" && (
        <div className="rounded-xl bg-[#141416] border border-white/[0.04] overflow-hidden">
          {/* Weekday headers */}
          <div className="grid grid-cols-7 border-b border-white/[0.04] bg-[#111113] text-center text-[11px] font-medium text-zinc-400 py-2.5">
            <div>Mon</div>
            <div>Tue</div>
            <div>Wed</div>
            <div>Thu</div>
            <div>Fri</div>
            <div>Sat</div>
            <div>Sun</div>
          </div>

          {/* Days cells */}
          <div className="grid grid-cols-7 auto-rows-fr divide-x divide-y divide-white/[0.03]">
            {days.map((day, idx) => {
              const dayTasks = getTasksForDay(day);
              const isCurrMonth = isSameMonth(day, currentMonth);
              const isToday = isSameDay(day, new Date("2026-11-02"));

              return (
                <div
                  key={idx}
                  className={`min-h-[110px] p-2 transition-colors ${
                    isCurrMonth ? "bg-[#141416]" : "bg-[#0c0c0e]/60 opacity-40"
                  } ${isToday ? "ring-1 ring-emerald-500/30 inset-0" : ""}`}
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <span
                      className={`text-[11px] font-mono font-medium ${
                        isToday
                          ? "w-5 h-5 rounded-full bg-emerald-500 text-zinc-950 flex items-center justify-center font-bold"
                          : isCurrMonth
                          ? "text-zinc-300"
                          : "text-zinc-600"
                      }`}
                    >
                      {format(day, "d")}
                    </span>

                    {dayTasks.length > 0 && (
                      <span className="text-[10px] text-zinc-500 font-mono">
                        {dayTasks.length} {dayTasks.length === 1 ? "task" : "tasks"}
                      </span>
                    )}
                  </div>

                  {/* Tasks in Day */}
                  <div className="space-y-1">
                    {dayTasks.slice(0, 3).map((task) => (
                      <div
                        key={task.id}
                        onClick={() => setSelectedTask(task)}
                        className="px-2 py-1 rounded bg-[#1c1c20] hover:bg-[#222228] border border-white/[0.04] text-[11px] cursor-pointer truncate transition-colors text-zinc-200"
                      >
                        <span className="text-zinc-500 font-mono mr-1">{task.taskId}</span>
                        {task.title}
                      </div>
                    ))}
                    {dayTasks.length > 3 && (
                      <div className="text-[10px] text-zinc-500 pl-1 font-mono">
                        +{dayTasks.length - 3} more
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Agenda View */}
      {viewMode === "agenda" && (
        <div className="space-y-3">
          {tasks
            .filter((t) => t.dueDate)
            .sort((a, b) => new Date(a.dueDate).getTime() - new Date(b.dueDate).getTime())
            .map((task) => (
              <div
                key={task.id}
                onClick={() => setSelectedTask(task)}
                className="p-3.5 rounded-xl bg-[#141416] border border-white/[0.04] hover:bg-[#18181b] flex items-center justify-between cursor-pointer transition-colors"
              >
                <div className="flex items-center gap-3">
                  <div className="flex flex-col items-center justify-center w-12 h-12 rounded-lg bg-[#0c0c0e] border border-white/[0.04]">
                    <span className="text-[10px] uppercase font-mono text-zinc-500">
                      {formatDate(task.dueDate, "MMM")}
                    </span>
                    <span className="text-sm font-bold text-white font-mono">
                      {formatDate(task.dueDate, "d")}
                    </span>
                  </div>

                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-[11px] text-zinc-500">{task.taskId}</span>
                      <span className="font-medium text-white text-xs">{task.title}</span>
                    </div>
                    <div className="text-[11px] text-zinc-400 mt-0.5">
                      {task.project?.client?.name} • {task.project?.name}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-3">
                  <span className="text-[10px] uppercase font-mono px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300">
                    {task.status.replace("_", " ")}
                  </span>
                  <div className="text-right text-[11px] text-zinc-500 font-mono">
                    {task.estimatedHours || 0}h est
                  </div>
                </div>
              </div>
            ))}
        </div>
      )}

      {/* Task Detail Contextual Drawer */}
      {selectedTask && (
        <TaskDetailDrawer
          task={selectedTask}
          currentUserId={currentUser.id}
          currentUserRole={currentUser.role}
          onClose={() => setSelectedTask(null)}
          onTaskUpdated={() => {}}
        />
      )}
    </div>
  );
}
