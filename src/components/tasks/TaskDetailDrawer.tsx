"use client";

import React, { useState } from "react";
import {
  X,
  Clock,
  Calendar,
  CheckSquare,
  MessageSquare,
  Check,
  RotateCcw,
  Send,
  Plus,
  AlertCircle,
} from "lucide-react";
import { formatDate } from "@/lib/utils";
import {
  updateTaskPropertyAction,
  updateTaskStatusAction,
  addTaskCommentAction,
  toggleTaskChecklistItemAction,
  addTaskChecklistItemAction,
} from "@/lib/tasks/actions";
import { approveTaskAction, requestTaskRevisionAction, submitTaskForReviewAction } from "@/lib/tasks/reviewActions";
import { Role } from "@prisma/client";

interface TaskDetailDrawerProps {
  task: any;
  currentUserId: string;
  currentUserRole: Role;
  onClose: () => void;
  onTaskUpdated?: (updatedTask: any) => void;
}

export function TaskDetailDrawer({
  task: initialTask,
  currentUserId,
  currentUserRole,
  onClose,
  onTaskUpdated,
}: TaskDetailDrawerProps) {
  const [task, setTask] = useState(initialTask);
  const [commentText, setCommentText] = useState("");
  const [newChecklistText, setNewChecklistText] = useState("");
  const [savingField, setSavingField] = useState<string | null>(null);
  const [actionLoading, setActionLoading] = useState(false);

  const isAdmin = currentUserRole === Role.ADMIN;
  const isManager = currentUserRole === Role.MANAGER;
  const isEmployee = currentUserRole === Role.EMPLOYEE;

  // Calculate actual hours
  let totalLoggedMinutes = 0;
  for (const log of task.workLogs || []) {
    totalLoggedMinutes += log.hours * 60 + log.minutes;
  }
  const loggedHours = Math.round((totalLoggedMinutes / 60) * 10) / 10;

  // Inline update helper
  const handlePropertyChange = async (field: string, value: any) => {
    setSavingField(field);
    const updated = { ...task, [field]: value };
    setTask(updated);
    if (onTaskUpdated) onTaskUpdated(updated);

    if (field === "status") {
      await updateTaskStatusAction(task.id, value);
    } else {
      await updateTaskPropertyAction(task.id, field, value);
    }
    setSavingField(null);
  };

  // Checklist toggle
  const handleToggleChecklist = async (itemId: string) => {
    const updatedChecklist = task.checklist.map((item: any) =>
      item.id === itemId ? { ...item, isCompleted: !item.isCompleted } : item
    );
    const updatedTask = { ...task, checklist: updatedChecklist };
    setTask(updatedTask);
    if (onTaskUpdated) onTaskUpdated(updatedTask);

    await toggleTaskChecklistItemAction(itemId);
  };

  // Add checklist item
  const handleAddChecklistItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newChecklistText.trim()) return;

    const res = await addTaskChecklistItemAction(task.id, newChecklistText);
    if (res?.item) {
      const updatedChecklist = [...(task.checklist || []), res.item];
      const updatedTask = { ...task, checklist: updatedChecklist };
      setTask(updatedTask);
      if (onTaskUpdated) onTaskUpdated(updatedTask);
      setNewChecklistText("");
    }
  };

  // Add comment
  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!commentText.trim()) return;

    const res = await addTaskCommentAction(task.id, commentText);
    if (res?.comment) {
      const updatedComments = [...(task.comments || []), res.comment];
      setTask({ ...task, comments: updatedComments });
      setCommentText("");
    }
  };

  // Review approval action
  const handleApprove = async () => {
    setActionLoading(true);
    await approveTaskAction(task.id, "Approved by manager.");
    const updated = { ...task, status: "COMPLETED" };
    setTask(updated);
    if (onTaskUpdated) onTaskUpdated(updated);
    setActionLoading(false);
  };

  const handleRequestRevision = async () => {
    const reason = prompt("Enter revision instructions for employee:", "Please update according to client comments.");
    if (!reason) return;
    setActionLoading(true);
    await requestTaskRevisionAction(task.id, reason);
    const updated = { ...task, status: "REVISION_REQUIRED" };
    setTask(updated);
    if (onTaskUpdated) onTaskUpdated(updated);
    setActionLoading(false);
  };

  const handleSubmitReview = async () => {
    const notes = prompt("Enter submission deliverable link or note:", "Deliverable completed and ready for review.");
    if (notes === null) return;
    setActionLoading(true);
    await submitTaskForReviewAction(task.id, notes);
    const updated = { ...task, status: "UNDER_REVIEW" };
    setTask(updated);
    if (onTaskUpdated) onTaskUpdated(updated);
    setActionLoading(false);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/60 backdrop-blur-xs transition-opacity"
        onClick={onClose}
      />

      {/* Side panel */}
      <div className="relative w-full max-w-2xl h-full bg-[#141416] border-l border-white/[0.04] shadow-2xl z-50 flex flex-col overflow-hidden text-xs">
        {/* Panel Header */}
        <div className="px-6 py-4 border-b border-white/[0.04] flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-zinc-500 font-medium">{task.taskId}</span>
            <span className="text-zinc-700">/</span>
            <span className="text-zinc-300 font-medium truncate max-w-xs">
              {task.project?.name}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg text-zinc-500 hover:text-white hover:bg-white/[0.06] transition-colors"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        {/* Action Status Bar (Manager Review / Employee Submit) */}
        <div className="px-6 py-3 bg-[#111113] border-b border-white/[0.04] flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <span className="text-zinc-500">Status:</span>
            <span className="px-2 py-0.5 rounded text-[10px] font-medium tracking-wide uppercase bg-white/[0.06] text-white">
              {task.status.replace("_", " ")}
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* Manager approval actions */}
            {(isAdmin || isManager) && task.status === "UNDER_REVIEW" && (
              <>
                <button
                  disabled={actionLoading}
                  onClick={handleApprove}
                  className="px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-400 text-zinc-950 font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
                >
                  <Check size={13} />
                  <span>Approve Deliverable</span>
                </button>
                <button
                  disabled={actionLoading}
                  onClick={handleRequestRevision}
                  className="px-3 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-300 hover:bg-amber-500/20 font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
                >
                  <RotateCcw size={13} />
                  <span>Request Revision</span>
                </button>
              </>
            )}

            {/* Employee submit action */}
            {task.status !== "UNDER_REVIEW" && task.status !== "COMPLETED" && (
              <button
                disabled={actionLoading}
                onClick={handleSubmitReview}
                className="px-3 py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 hover:bg-emerald-500/20 font-medium flex items-center gap-1.5 transition-colors disabled:opacity-50"
              >
                <Send size={13} />
                <span>Submit for Review</span>
              </button>
            )}
          </div>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-6">
          {/* Editable Title */}
          <div>
            <input
              type="text"
              value={task.title}
              onChange={(e) => handlePropertyChange("title", e.target.value)}
              className="w-full text-lg font-semibold text-white bg-transparent border-0 focus:outline-none focus:ring-1 focus:ring-white/20 rounded p-1"
              placeholder="Task title..."
            />
          </div>

          {/* Properties Grid (Notion database style) */}
          <div className="grid grid-cols-2 gap-y-3.5 gap-x-6 p-4 rounded-xl bg-[#161619] border border-white/[0.04]">
            {/* Status Select */}
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Status</span>
              <select
                value={task.status}
                onChange={(e) => handlePropertyChange("status", e.target.value)}
                className="px-2.5 py-1 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none"
              >
                <option value="BACKLOG">Backlog</option>
                <option value="ASSIGNED">Assigned</option>
                <option value="IN_PROGRESS">In Progress</option>
                <option value="UNDER_REVIEW">Under Review</option>
                <option value="REVISION_REQUIRED">Revision Required</option>
                <option value="COMPLETED" disabled={isEmployee}>
                  Completed {isEmployee ? "(Review only)" : ""}
                </option>
              </select>
            </div>

            {/* Priority Select */}
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Priority</span>
              <select
                value={task.priority}
                onChange={(e) => handlePropertyChange("priority", e.target.value)}
                className="px-2.5 py-1 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none"
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
                <option value="URGENT">Urgent</option>
              </select>
            </div>

            {/* Due Date */}
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Due Date</span>
              <input
                type="date"
                defaultValue={task.dueDate ? new Date(task.dueDate).toISOString().split("T")[0] : ""}
                onChange={(e) => handlePropertyChange("dueDate", e.target.value)}
                className="px-2.5 py-1 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-zinc-300 focus:outline-none"
              />
            </div>

            {/* Hours comparison */}
            <div className="flex items-center justify-between">
              <span className="text-zinc-500">Hours (Act / Est)</span>
              <div className="flex items-center gap-1 font-mono text-zinc-400">
                <span className="text-emerald-400 font-medium">{loggedHours}h</span>
                <span>/</span>
                <input
                  type="number"
                  step="0.5"
                  value={task.estimatedHours || 0}
                  onChange={(e) => handlePropertyChange("estimatedHours", e.target.value)}
                  className="w-14 px-1.5 py-0.5 rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-center text-zinc-300 focus:outline-none"
                />
              </div>
            </div>

            {/* Client & Project */}
            <div className="col-span-2 flex items-center justify-between pt-3 border-t border-white/[0.04]">
              <span className="text-zinc-500">Client & Project</span>
              <span className="font-medium text-zinc-300">
                {task.project?.client?.name} — {task.project?.name}
              </span>
            </div>

            {/* Assignees */}
            <div className="col-span-2 flex items-center justify-between">
              <span className="text-zinc-500">Assignees</span>
              <div className="flex items-center gap-1.5">
                {task.assignments?.map((a: any) => (
                  <span
                    key={a.employeeId}
                    className="px-2 py-0.5 rounded bg-white/[0.06] text-zinc-300 font-medium"
                  >
                    {a.employee?.user?.name}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Description */}
          <div>
            <h3 className="font-medium text-zinc-400 mb-2 uppercase text-[10px] tracking-wider">
              Description & Specifications
            </h3>
            <textarea
              rows={3}
              value={task.description || ""}
              onChange={(e) => handlePropertyChange("description", e.target.value)}
              placeholder="Add technical context, deliverable criteria, or assets..."
              className="w-full p-3 rounded-xl bg-[#161619] border border-white/[0.04] text-zinc-200 placeholder:text-zinc-600 focus:outline-none focus:border-white/20 leading-relaxed text-xs"
            />
          </div>

          {/* Checklist */}
          <div>
            <h3 className="font-medium text-zinc-400 mb-2.5 uppercase text-[10px] tracking-wider flex items-center justify-between">
              <span>Task Checklist ({task.checklist?.filter((c: any) => c.isCompleted).length || 0}/{task.checklist?.length || 0})</span>
            </h3>

            <div className="space-y-1.5 mb-3">
              {task.checklist?.map((item: any) => (
                <div
                  key={item.id}
                  onClick={() => handleToggleChecklist(item.id)}
                  className="flex items-center gap-2.5 p-2 rounded-lg hover:bg-white/[0.03] cursor-pointer group"
                >
                  <input
                    type="checkbox"
                    checked={item.isCompleted}
                    onChange={() => {}}
                    className="rounded bg-[#0c0c0e] border-white/20 text-emerald-500 focus:ring-0 cursor-pointer"
                  />
                  <span
                    className={`flex-1 ${
                      item.isCompleted
                        ? "line-through text-zinc-500"
                        : "text-zinc-300"
                    }`}
                  >
                    {item.title}
                  </span>
                </div>
              ))}
            </div>

            <form onSubmit={handleAddChecklistItem} className="flex items-center gap-2">
              <input
                type="text"
                value={newChecklistText}
                onChange={(e) => setNewChecklistText(e.target.value)}
                placeholder="+ Add checklist step..."
                className="flex-1 px-3 py-1.5 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20"
              />
              <button
                type="submit"
                className="px-3 py-1.5 rounded-lg bg-white text-zinc-950 text-xs font-medium hover:bg-zinc-200"
              >
                Add
              </button>
            </form>
          </div>

          {/* Audit & Review History */}
          {task.reviewHistory && task.reviewHistory.length > 0 && (
            <div>
              <h3 className="font-medium text-zinc-400 mb-2 uppercase text-[10px] tracking-wider">
                Review Audit Trail
              </h3>
              <div className="space-y-1.5 bg-[#161619] p-3 rounded-xl border border-white/[0.04]">
                {task.reviewHistory.map((rev: any) => (
                  <div key={rev.id} className="flex items-center justify-between text-[11px] py-1 border-b border-white/[0.04] last:border-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium uppercase text-[9px] px-1.5 py-0.5 rounded bg-white/[0.06] text-zinc-300">
                        {rev.action}
                      </span>
                      <span className="text-zinc-300">
                        {rev.comments || "Status update"}
                      </span>
                    </div>
                    <span className="text-zinc-500">{formatDate(rev.createdAt, "MMM d, h:mm a")}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Comments & Activity Thread */}
          <div>
            <h3 className="font-medium text-zinc-400 mb-2.5 uppercase text-[10px] tracking-wider flex items-center gap-1.5">
              <MessageSquare size={13} />
              <span>Discussion & Feedback</span>
            </h3>

            <div className="space-y-2 mb-3">
              {task.comments?.length === 0 ? (
                <div className="p-4 text-center text-zinc-600 italic">
                  No comments yet. Start the thread below.
                </div>
              ) : (
                task.comments?.map((c: any) => (
                  <div key={c.id} className="p-3 rounded-xl bg-[#161619] border border-white/[0.04] space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-zinc-200">
                        {c.user?.name}
                      </span>
                      <span className="text-[10px] text-zinc-500">
                        {formatDate(c.createdAt, "MMM d, h:mm a")}
                      </span>
                    </div>
                    <p className="text-zinc-300 leading-relaxed">
                      {c.content}
                    </p>
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleAddComment} className="flex items-center gap-2">
              <input
                type="text"
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="Write a message or update..."
                className="flex-1 px-3 py-2 text-xs rounded-lg bg-[#0c0c0e] border border-white/[0.06] text-white placeholder:text-zinc-600 focus:outline-none focus:border-white/20"
              />
              <button
                type="submit"
                className="px-3.5 py-2 rounded-lg bg-white text-zinc-950 text-xs font-medium hover:bg-zinc-200 transition-colors"
              >
                Send
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
