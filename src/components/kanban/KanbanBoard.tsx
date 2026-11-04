"use client";

import React, { useState, useMemo } from "react";
import {
  DndContext,
  DragOverlay,
  closestCorners,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragStartEvent,
  DragEndEvent,
} from "@dnd-kit/core";
import { KanbanColumn } from "./KanbanColumn";
import { TaskCard } from "./TaskCard";
import { TaskDetailDrawer } from "@/components/tasks/TaskDetailDrawer";
import { TaskStatus, Role, Priority } from "@prisma/client";
import { updateTaskStatusAction, createTaskAction } from "@/lib/tasks/actions";
import { Search, Plus, AlertCircle, X } from "lucide-react";

const COLUMNS: { id: TaskStatus; title: string; color: string }[] = [
  { id: TaskStatus.BACKLOG, title: "Backlog", color: "#71717a" },
  { id: TaskStatus.ASSIGNED, title: "Assigned", color: "#60a5fa" },
  { id: TaskStatus.IN_PROGRESS, title: "In Progress", color: "#34d399" },
  { id: TaskStatus.UNDER_REVIEW, title: "Under Review", color: "#c084fc" },
  { id: TaskStatus.REVISION_REQUIRED, title: "Revision Required", color: "#fbbf24" },
  { id: TaskStatus.COMPLETED, title: "Completed", color: "#10b981" },
];

interface KanbanBoardProps {
  initialTasks: any[];
  currentUser: {
    id: string;
    role: Role;
  };
  projects: any[];
  departments: any[];
  employees: any[];
}

export function KanbanBoard({
  initialTasks,
  currentUser,
  projects,
  departments,
  employees,
}: KanbanBoardProps) {
  const [tasks, setTasks] = useState(initialTasks);
  const [activeTask, setActiveTask] = useState<any | null>(null);
  const [selectedTask, setSelectedTask] = useState<any | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [priorityFilter, setPriorityFilter] = useState("ALL");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [selectedProject, setSelectedProject] = useState("ALL");

  // New task modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newProjectId, setNewProjectId] = useState(projects[0]?.id || "");
  const [newDepartmentId, setNewDepartmentId] = useState("");
  const [newPriority, setNewPriority] = useState<Priority>(Priority.MEDIUM);
  const [newStatus, setNewStatus] = useState<TaskStatus>(TaskStatus.BACKLOG);
  const [newDueDate, setNewDueDate] = useState("");
  const [newEstimatedHours, setNewEstimatedHours] = useState("10");
  const [addLoading, setAddLoading] = useState(false);

  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 5,
      },
    }),
    useSensor(KeyboardSensor)
  );

  // Filtered task set
  const filteredTasks = useMemo(() => {
    return tasks.filter((t) => {
      const matchSearch =
        t.title.toLowerCase().includes(search.toLowerCase()) ||
        t.taskId.toLowerCase().includes(search.toLowerCase()) ||
        t.project?.name.toLowerCase().includes(search.toLowerCase()) ||
        t.project?.client?.name.toLowerCase().includes(search.toLowerCase());

      const matchPriority = priorityFilter === "ALL" || t.priority === priorityFilter;
      const matchProject = selectedProject === "ALL" || t.projectId === selectedProject;

      const isOverdue =
        t.dueDate && new Date(t.dueDate) < new Date() && t.status !== TaskStatus.COMPLETED;
      const matchOverdue = !overdueOnly || isOverdue;

      return matchSearch && matchPriority && matchProject && matchOverdue;
    });
  }, [tasks, search, priorityFilter, selectedProject, overdueOnly]);

  const handleDragStart = (event: DragStartEvent) => {
    const task = tasks.find((t) => t.id === event.active.id);
    setActiveTask(task || null);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveTask(null);

    if (!over) return;

    const activeId = active.id as string;
    const overId = over.id as string;

    // Determine target column
    let targetStatus: TaskStatus | null = null;
    const isColumn = COLUMNS.some((c) => c.id === overId);
    if (isColumn) {
      targetStatus = overId as TaskStatus;
    } else {
      const overTask = tasks.find((t) => t.id === overId);
      if (overTask) {
        targetStatus = overTask.status;
      }
    }

    if (!targetStatus) return;

    const currentTask = tasks.find((t) => t.id === activeId);
    if (!currentTask || currentTask.status === targetStatus) return;

    // Enforce role rule: Employee cannot mark task directly as COMPLETED
    if (currentUser.role === Role.EMPLOYEE && targetStatus === TaskStatus.COMPLETED) {
      alert("Employees cannot mark tasks as Completed directly. Please move to 'Under Review' to submit for manager approval.");
      return;
    }

    // Optimistically update
    setTasks((prev) =>
      prev.map((t) => (t.id === activeId ? { ...t, status: targetStatus } : t))
    );

    // Call server action
    const res = await updateTaskStatusAction(activeId, targetStatus);
    if ((res as any)?.error) {
      // Revert if error
      setTasks((prev) =>
        prev.map((t) => (t.id === activeId ? { ...t, status: currentTask.status } : t))
      );
      alert((res as any).error);
    }
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    setAddLoading(true);

    const formData = new FormData();
    formData.append("title", newTitle);
    formData.append("projectId", newProjectId);
    if (newDepartmentId) formData.append("departmentId", newDepartmentId);
    formData.append("priority", newPriority);
    formData.append("status", newStatus);
    if (newDueDate) formData.append("dueDate", newDueDate);
    formData.append("estimatedHours", newEstimatedHours);

    const res = await createTaskAction(formData);
    if (res?.success) {
      setShowAddModal(false);
      setNewTitle("");
      setAddLoading(false);
      window.location.reload();
    } else {
      alert(res?.error || "Error creating task");
      setAddLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Top Filter and Action Bar (Image 1 / Image 4 borderless style) */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 p-2.5 rounded-xl bg-[#141416] border border-white/[0.04]">
        <div className="relative flex-1">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search board by task ID, title, client, or project..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.04] text-white placeholder:text-zinc-500 focus:outline-none focus:border-white/20 transition-colors"
          />
          <Search className="absolute left-2.5 top-2 text-zinc-500" size={14} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Project Filter */}
          <select
            value={selectedProject}
            onChange={(e) => setSelectedProject(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-zinc-300 focus:outline-none focus:border-white/20"
          >
            <option value="ALL">All Projects</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          {/* Priority Filter */}
          <select
            value={priorityFilter}
            onChange={(e) => setPriorityFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg bg-[#1a1a1e] border border-white/[0.04] text-zinc-300 focus:outline-none focus:border-white/20"
          >
            <option value="ALL">All Priorities</option>
            <option value="LOW">Low</option>
            <option value="MEDIUM">Medium</option>
            <option value="HIGH">High</option>
            <option value="URGENT">Urgent</option>
          </select>

          {/* Overdue Toggle */}
          <button
            onClick={() => setOverdueOnly(!overdueOnly)}
            className={`px-2.5 py-1.5 text-xs rounded-lg border flex items-center gap-1.5 transition-colors ${
              overdueOnly
                ? "bg-rose-500/10 border-rose-500/20 text-rose-400 font-medium"
                : "border-white/[0.04] bg-[#1a1a1e] text-zinc-400 hover:text-white"
            }`}
          >
            <AlertCircle size={13} />
            <span>Overdue only</span>
          </button>

          {/* Add Task Button */}
          <button
            onClick={() => {
              setNewStatus(TaskStatus.BACKLOG);
              setShowAddModal(true);
            }}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white text-zinc-900 text-xs font-medium hover:bg-zinc-200 transition-colors"
          >
            <Plus size={14} />
            <span>New Task</span>
          </button>
        </div>
      </div>

      {/* Kanban Board Columns Horizontal Scroll Canvas */}
      <DndContext
        sensors={sensors}
        collisionDetection={closestCorners}
        onDragStart={handleDragStart}
        onDragEnd={handleDragEnd}
      >
        <div className="flex gap-4 overflow-x-auto pb-4 pt-1 select-none">
          {COLUMNS.map((col) => {
            const colTasks = filteredTasks.filter((t) => t.status === col.id);
            return (
              <KanbanColumn
                key={col.id}
                id={col.id}
                title={col.title}
                color={col.color}
                tasks={colTasks}
                onTaskClick={(t) => setSelectedTask(t)}
                onAddTask={(status) => {
                  setNewStatus(status as TaskStatus);
                  setShowAddModal(true);
                }}
              />
            );
          })}
        </div>

        <DragOverlay>
          {activeTask ? <TaskCard task={activeTask} onClick={() => {}} /> : null}
        </DragOverlay>
      </DndContext>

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

      {/* Add Task Modal */}
      {showAddModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-[#141416] rounded-2xl border border-white/[0.08] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Create New Task
                </h2>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Create a task bound to a project and client deliverable.
                </p>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="p-1 rounded-md text-zinc-500 hover:text-white hover:bg-white/[0.06]"
              >
                <X size={16} />
              </button>
            </div>

            <form onSubmit={handleCreateTask} className="space-y-4">
              <div>
                <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                  Task Title *
                </label>
                <input
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="e.g. Implement Webhook Handler for Stripe Events"
                  className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Project *
                  </label>
                  <select
                    required
                    value={newProjectId}
                    onChange={(e) => setNewProjectId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.client?.name})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Department
                  </label>
                  <select
                    value={newDepartmentId}
                    onChange={(e) => setNewDepartmentId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    <option value="">-- None / Cross-team --</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Initial Status
                  </label>
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value as TaskStatus)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    {COLUMNS.map((col) => (
                      <option key={col.id} value={col.id}>
                        {col.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Priority
                  </label>
                  <select
                    value={newPriority}
                    onChange={(e) => setNewPriority(e.target.value as Priority)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  >
                    <option value="LOW">Low</option>
                    <option value="MEDIUM">Medium</option>
                    <option value="HIGH">High</option>
                    <option value="URGENT">Urgent</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Due Date
                  </label>
                  <input
                    type="date"
                    value={newDueDate}
                    onChange={(e) => setNewDueDate(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>

                <div>
                  <label className="block text-xs font-medium text-zinc-300 mb-1.5">
                    Estimated Hours
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    value={newEstimatedHours}
                    onChange={(e) => setNewEstimatedHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none focus:border-white/20"
                  />
                </div>
              </div>

              <div className="pt-4 flex items-center justify-end gap-2 border-t border-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3.5 py-1.5 rounded-lg border border-white/[0.06] text-zinc-400 hover:text-white hover:bg-white/[0.04]"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={addLoading}
                  className="px-4 py-1.5 rounded-lg bg-white text-zinc-950 font-medium hover:bg-zinc-200 transition-colors disabled:opacity-50"
                >
                  {addLoading ? "Creating..." : "Create Task"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
