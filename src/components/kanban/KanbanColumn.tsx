"use client";

import React from "react";
import { useDroppable } from "@dnd-kit/core";
import {
  SortableContext,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { TaskCard } from "./TaskCard";
import { Plus } from "lucide-react";

interface KanbanColumnProps {
  id: string;
  title: string;
  color: string;
  tasks: any[];
  onTaskClick: (task: any) => void;
  onAddTask: (status: string) => void;
}

export function KanbanColumn({
  id,
  title,
  color,
  tasks,
  onTaskClick,
  onAddTask,
}: KanbanColumnProps) {
  const { setNodeRef, isOver } = useDroppable({ id });

  return (
    <div className="flex flex-col w-72 flex-shrink-0 bg-[#111114] rounded-2xl border border-white/[0.04] overflow-hidden max-h-[calc(100vh-175px)]">
      {/* Column Header */}
      <div className="px-4 py-3 flex items-center justify-between border-b border-white/[0.04]">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />
          <span className="text-xs font-medium text-white/90">
            {title}
          </span>
          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white/[0.06] text-zinc-400 font-medium">
            {tasks.length}
          </span>
        </div>

        <button
          onClick={() => onAddTask(id)}
          className="p-1 rounded-md text-zinc-400 hover:text-white hover:bg-white/[0.06] transition-colors"
          title={`Add task to ${title}`}
        >
          <Plus size={14} />
        </button>
      </div>

      {/* Task List (Droppable area) */}
      <div
        ref={setNodeRef}
        className={`flex-1 p-2.5 overflow-y-auto space-y-2.5 transition-colors min-h-[180px] ${
          isOver ? "bg-white/[0.02] ring-1 ring-emerald-500/30 rounded-b-2xl" : ""
        }`}
      >
        <SortableContext items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
          {tasks.map((task) => (
            <TaskCard key={task.id} task={task} onClick={() => onTaskClick(task)} />
          ))}
        </SortableContext>

        {tasks.length === 0 && (
          <div className="h-28 border border-dashed border-white/[0.05] rounded-xl flex items-center justify-center text-[11px] text-zinc-500">
            No tasks in this lane
          </div>
        )}
      </div>
    </div>
  );
}
