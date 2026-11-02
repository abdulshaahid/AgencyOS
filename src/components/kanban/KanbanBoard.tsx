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
import { Search, Filter, Plus, AlertCircle, ArrowUpDown } from "lucide-react";

const COLUMNS: { id: TaskStatus; title: string; color: string }[] = [
  { id: TaskStatus.BACKLOG, title: "Backlog", color: "#888888" },
  { id: TaskStatus.ASSIGNED, title: "Assigned", color: "#5389C9" },
  { id: TaskStatus.IN_PROGRESS, title: "In Progress", color: "#2CCB8F" },
  { id: TaskStatus.UNDER_REVIEW, title: "Under Review", color: "#9333EA" },
  { id: TaskStatus.REVISION_REQUIRED, title: "Revision Required", color: "#D99A36" },
  { id: TaskStatus.COMPLETED, title: "Completed", color: "#239B70" },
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

  // New task quick modal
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
    if (task) setActiveTask(task);
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    setActiveTask(null);

    if (!over) return;

    const taskId = active.id as string;
    const overId = over.id as string;

    // Check if target is a column or a task in a column
    let targetStatus: TaskStatus | null = null;

    if (COLUMNS.some((col) => col.id === overId)) {
      targetStatus = overId as TaskStatus;
    } else {
      const overTask = tasks.find((t) => t.id === overId);
      if (overTask) targetStatus = overTask.status;
    }

    if (!targetStatus) return;

    const currentTask = tasks.find((t) => t.id === taskId);
    if (!currentTask || currentTask.status === targetStatus) return;

    // Guard: Prevent employee from moving to COMPLETED directly
    if (currentUser.role === Role.EMPLOYEE && targetStatus === TaskStatus.COMPLETED) {
      alert("Employees cannot approve tasks directly. Please drop into 'Under Review' for manager sign-off.");
      return;
    }

    // Optimistic UI Update
    const previousStatus = currentTask.status;
    setTasks((prev) =>
      prev.map((t) => (t.id === taskId ? { ...t, status: targetStatus } : t))
    );

    try {
      await updateTaskStatusAction(taskId, targetStatus);
    } catch (err: any) {
      // Rollback on failure
      setTasks((prev) =>
        prev.map((t) => (t.id === taskId ? { ...t, status: previousStatus } : t))
      );
      alert(err.message || "Failed to update task status.");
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
      {/* Top Filter and Action Bar */}
      <div className="flex flex-col md:flex-row items-stretch md:items-center justify-between gap-3 p-3 rounded-xl border border-[#EAEAEA] dark:border-[#303030] bg-white dark:bg-[#1E1E1E]">
        <div className="relative flex-1">
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search board by task ID, title, client, or project..."
            className="w-full pl-9 pr-3 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white transition-colors"
          />
          <Search className="absolute left-2.5 top-2 text-[#888888]" size={14} />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Project Filter */}
          <select
            value={selectedProject}
            onChange={(e) => setSelectedProject(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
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
            className="px-2.5 py-1.5 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] text-neutral-700 dark:text-neutral-300 focus:outline-none"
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
                ? "bg-rose-50 border-rose-200 text-rose-700 dark:bg-rose-950/40 dark:border-rose-900 dark:text-rose-400 font-semibold"
                : "border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] text-[#888888] hover:text-[#202020] dark:hover:text-white"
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
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#202020] dark:bg-white text-white dark:text-[#202020] text-xs font-medium hover:opacity-90 transition-opacity shadow-xs"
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
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-xs p-4">
          <div className="w-full max-w-lg bg-white dark:bg-[#202020] rounded-xl border border-[#EAEAEA] dark:border-[#303030] shadow-2xl p-6 max-h-[90vh] overflow-y-auto text-xs">
            <h2 className="text-base font-semibold text-[#202020] dark:text-neutral-100 mb-1">
              Create New Task
            </h2>
            <p className="text-xs text-[#888888] mb-4">
              Create a task bound to a project and client deliverable.
            </p>

            <form onSubmit={handleCreateTask} className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Task Title *
                </label>
                <input
                  type="text"
                  required
                  value={newTitle}
                  onChange={(e) => setNewTitle(e.target.value)}
                  placeholder="e.g. Implement Webhook Handler for Stripe Events"
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Project *
                  </label>
                  <select
                    required
                    value={newProjectId}
                    onChange={(e) => setNewProjectId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name} ({p.client?.name})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Department
                  </label>
                  <select
                    value={newDepartmentId}
                    onChange={(e) => setNewDepartmentId(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value="">-- None / Cross-team --</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Initial Column
                  </label>
                  <select
                    value={newStatus}
                    onChange={(e) => setNewStatus(e.target.value as TaskStatus)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    {COLUMNS.map((col) => (
                      <option key={col.id} value={col.id}>
                        {col.title}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Priority
                  </label>
                  <select
                    value={newPriority}
                    onChange={(e) => setNewPriority(e.target.value as Priority)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                  >
                    <option value={Priority.LOW}>Low</option>
                    <option value={Priority.MEDIUM}>Medium</option>
                    <option value={Priority.HIGH}>High</option>
                    <option value={Priority.URGENT}>Urgent</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                    Est. Hours
                  </label>
                  <input
                    type="number"
                    step="0.5"
                    value={newEstimatedHours}
                    onChange={(e) => setNewEstimatedHours(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none font-mono"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-neutral-700 dark:text-neutral-300 mb-1">
                  Target Due Date
                </label>
                <input
                  type="date"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
                />
              </div>

              <div className="flex items-center justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="px-3 py-1.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] text-neutral-700 dark:text-neutral-300 hover:bg-black/5 dark:hover:bg-white/5"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={addLoading}
                  className="px-3.5 py-1.5 rounded-lg bg-[#202020] text-white dark:bg-white dark:text-[#202020] font-medium hover:opacity-90 disabled:opacity-50"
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
