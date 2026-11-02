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
    <div className="flex flex-col w-72 flex-shrink-0 bg-[#FAFAF9] dark:bg-[#181818] rounded-xl border border-[#EAEAEA] dark:border-[#303030] overflow-hidden max-h-[calc(100vh-170px)]">
      {/* Column Header */}
      <div className="px-3.5 py-2.5 flex items-center justify-between border-b border-[#EAEAEA]/80 dark:border-[#303030]/80">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />
          <span className="text-xs font-semibold text-neutral-800 dark:text-neutral-200">
            {title}
          </span>
          <span className="text-[10px] font-mono px-1.5 py-0.2 rounded-full bg-black/5 dark:bg-white/10 text-[#888888]">
            {tasks.length}
          </span>
        </div>

        <button
          onClick={() => onAddTask(id)}
          className="p-1 rounded text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
          title={`Add task to ${title}`}
        >
          <Plus size={14} />
        </button>
      </div>

      {/* Task List (Droppable area) */}
      <div
        ref={setNodeRef}
        className={`flex-1 p-2.5 overflow-y-auto space-y-2.5 transition-colors min-h-[160px] ${
          isOver ? "bg-[#2CCB8F]/5 ring-1 ring-[#2CCB8F]/40 rounded-b-xl" : ""
        }`}
      >
        <SortableContext items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
          {tasks.map((task) => (
            <TaskCard key={task.id} task={task} onClick={() => onTaskClick(task)} />
          ))}
        </SortableContext>

        {tasks.length === 0 && (
          <div className="h-24 border border-dashed border-[#EAEAEA] dark:border-[#303030] rounded-lg flex items-center justify-center text-[11px] text-[#888888]">
            No tasks here
          </div>
        )}
      </div>
    </div>
  );
}
