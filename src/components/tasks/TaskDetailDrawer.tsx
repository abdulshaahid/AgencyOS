"use client";

import React, { useState } from "react";
import {
  X,
  Clock,
  Calendar,
  CheckSquare,
  MessageSquare,
  Paperclip,
  Check,
  RotateCcw,
  Send,
  Plus,
  AlertCircle,
  ExternalLink,
  Trash2,
} from "lucide-react";
import { formatDate, formatHours, getPriorityColor, getStatusColor } from "@/lib/utils";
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
        className="fixed inset-0 bg-black/40 backdrop-blur-xs transition-opacity"
        onClick={onClose}
      />

      {/* Side panel */}
      <div className="relative w-full max-w-2xl h-full bg-white dark:bg-[#1E1E1E] border-l border-[#EAEAEA] dark:border-[#303030] shadow-2xl z-50 flex flex-col overflow-hidden text-xs">
        {/* Panel Header */}
        <div className="px-6 py-4 border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between flex-shrink-0">
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-[#888888] font-medium">{task.taskId}</span>
            <span className="text-[#CCCCCC] dark:text-[#505050]">/</span>
            <span className="text-neutral-700 dark:text-neutral-300 font-medium truncate max-w-xs">
              {task.project?.name}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="p-1.5 rounded-md text-[#888888] hover:text-[#202020] dark:hover:text-white hover:bg-black/5 dark:hover:bg-white/5 transition-colors"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        {/* Action Status Bar (Manager Review / Employee Submit) */}
        <div className="px-6 py-3 bg-[#FAFAF9] dark:bg-[#181818] border-b border-[#EAEAEA] dark:border-[#303030] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="text-[#888888]">Current Status:</span>
            <span
              className={`px-2 py-0.5 rounded border uppercase text-[10px] font-semibold ${getStatusColor(
                task.status
              )}`}
            >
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
                  className="px-3 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-medium flex items-center gap-1 shadow-xs transition-colors disabled:opacity-50"
                >
                  <Check size={12} />
                  <span>Approve Deliverable</span>
                </button>
                <button
                  disabled={actionLoading}
                  onClick={handleRequestRevision}
                  className="px-3 py-1 rounded-md border border-amber-300 dark:border-amber-700 text-amber-700 dark:text-amber-400 hover:bg-amber-50 dark:hover:bg-amber-950/30 font-medium flex items-center gap-1 transition-colors disabled:opacity-50"
                >
                  <RotateCcw size={12} />
                  <span>Request Revision</span>
                </button>
              </>
            )}

            {/* Employee submit action */}
            {task.status !== "UNDER_REVIEW" && task.status !== "COMPLETED" && (
              <button
                disabled={actionLoading}
                onClick={handleSubmitReview}
                className="px-3 py-1 rounded-md bg-[#2CCB8F] hover:bg-[#24b07a] text-white font-medium flex items-center gap-1 shadow-xs transition-colors disabled:opacity-50"
              >
                <Send size={12} />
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
              className="w-full text-lg font-bold text-[#202020] dark:text-neutral-100 bg-transparent border-0 focus:outline-none focus:ring-1 focus:ring-[#2CCB8F] rounded p-1"
              placeholder="Task title..."
            />
          </div>

          {/* Properties Grid (Notion database style) */}
          <div className="grid grid-cols-2 gap-y-3 gap-x-6 p-4 rounded-lg bg-[#FAFAF9] dark:bg-[#181818] border border-[#EAEAEA] dark:border-[#303030]">
            {/* Status Select */}
            <div className="flex items-center justify-between">
              <span className="text-[#888888]">Status</span>
              <select
                value={task.status}
                onChange={(e) => handlePropertyChange("status", e.target.value)}
                className="px-2 py-1 rounded border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#202020] text-[#202020] dark:text-neutral-200 focus:outline-none"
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
              <span className="text-[#888888]">Priority</span>
              <select
                value={task.priority}
                onChange={(e) => handlePropertyChange("priority", e.target.value)}
                className="px-2 py-1 rounded border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#202020] text-[#202020] dark:text-neutral-200 focus:outline-none"
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
                <option value="URGENT">Urgent</option>
              </select>
            </div>

            {/* Due Date */}
            <div className="flex items-center justify-between">
              <span className="text-[#888888]">Due Date</span>
              <input
                type="date"
                defaultValue={task.dueDate ? new Date(task.dueDate).toISOString().split("T")[0] : ""}
                onChange={(e) => handlePropertyChange("dueDate", e.target.value)}
                className="px-2 py-1 rounded border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#202020] text-[#202020] dark:text-neutral-200 focus:outline-none"
              />
            </div>

            {/* Hours comparison */}
            <div className="flex items-center justify-between">
              <span className="text-[#888888]">Hours (Act / Est)</span>
              <div className="flex items-center gap-1 font-mono">
                <span className="text-[#2CCB8F] font-bold">{loggedHours}h</span>
                <span>/</span>
                <input
                  type="number"
                  step="0.5"
                  value={task.estimatedHours || 0}
                  onChange={(e) => handlePropertyChange("estimatedHours", e.target.value)}
                  className="w-14 px-1 py-0.5 rounded border border-[#EAEAEA] dark:border-[#333333] bg-white dark:bg-[#202020] text-center focus:outline-none"
                />
              </div>
            </div>

            {/* Client & Project */}
            <div className="col-span-2 flex items-center justify-between pt-2 border-t border-[#EAEAEA]/80 dark:border-[#303030]/80">
              <span className="text-[#888888]">Client & Project</span>
              <span className="font-medium text-neutral-800 dark:text-neutral-200">
                {task.project?.client?.name} — {task.project?.name}
              </span>
            </div>

            {/* Assignees */}
            <div className="col-span-2 flex items-center justify-between">
              <span className="text-[#888888]">Assignees</span>
              <div className="flex items-center gap-1.5">
                {task.assignments?.map((a: any) => (
                  <span
                    key={a.employeeId}
                    className="px-2 py-0.5 rounded bg-black/5 dark:bg-white/10 text-[#202020] dark:text-white font-medium"
                  >
                    {a.employee?.user?.name}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Description */}
          <div>
            <h3 className="font-semibold text-neutral-800 dark:text-neutral-200 mb-1.5 uppercase text-[10px] tracking-wider text-[#888888]">
              Description & Specifications
            </h3>
            <textarea
              rows={3}
              value={task.description || ""}
              onChange={(e) => handlePropertyChange("description", e.target.value)}
              placeholder="Add technical context, deliverable criteria, or assets..."
              className="w-full p-2.5 rounded-lg border border-[#EAEAEA] dark:border-[#303030] bg-[#FAFAF9] dark:bg-[#181818] focus:outline-none focus:border-[#202020] dark:focus:border-white leading-relaxed text-xs"
            />
          </div>

          {/* Checklist */}
          <div>
            <h3 className="font-semibold text-neutral-800 dark:text-neutral-200 mb-2 uppercase text-[10px] tracking-wider text-[#888888] flex items-center justify-between">
              <span>Task Checklist ({task.checklist?.filter((c: any) => c.isCompleted).length || 0}/{task.checklist?.length || 0})</span>
            </h3>

            <div className="space-y-1.5 mb-2.5">
              {task.checklist?.map((item: any) => (
                <div
                  key={item.id}
                  onClick={() => handleToggleChecklist(item.id)}
                  className="flex items-center gap-2 p-1.5 rounded hover:bg-black/3 dark:hover:bg-white/3 cursor-pointer group"
                >
                  <input
                    type="checkbox"
                    checked={item.isCompleted}
                    onChange={() => {}}
                    className="rounded text-[#2CCB8F] focus:ring-0 cursor-pointer"
                  />
                  <span
                    className={`flex-1 ${
                      item.isCompleted
                        ? "line-through text-[#888888]"
                        : "text-neutral-800 dark:text-neutral-200"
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
                className="flex-1 px-2.5 py-1 text-xs rounded border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none"
              />
              <button
                type="submit"
                className="px-2.5 py-1 rounded bg-[#202020] text-white dark:bg-white dark:text-[#202020] text-xs font-medium"
              >
                Add
              </button>
            </form>
          </div>

          {/* Audit & Review History */}
          {task.reviewHistory && task.reviewHistory.length > 0 && (
            <div>
              <h3 className="font-semibold text-neutral-800 dark:text-neutral-200 mb-2 uppercase text-[10px] tracking-wider text-[#888888]">
                Review Audit Trail
              </h3>
              <div className="space-y-1.5 bg-[#FAFAF9] dark:bg-[#181818] p-3 rounded-lg border border-[#EAEAEA] dark:border-[#303030]">
                {task.reviewHistory.map((rev: any) => (
                  <div key={rev.id} className="flex items-center justify-between text-[11px] py-1 border-b border-[#EAEAEA]/60 dark:border-[#303030]/60 last:border-0">
                    <div className="flex items-center gap-2">
                      <span className="font-bold uppercase text-[9px] px-1.5 py-0.2 rounded bg-black/5 dark:bg-white/10">
                        {rev.action}
                      </span>
                      <span className="text-neutral-700 dark:text-neutral-300">
                        {rev.comments || "Status update"}
                      </span>
                    </div>
                    <span className="text-[#888888]">{formatDate(rev.createdAt, "MMM d, h:mm a")}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Comments & Activity Thread */}
          <div>
            <h3 className="font-semibold text-neutral-800 dark:text-neutral-200 mb-2 uppercase text-[10px] tracking-wider text-[#888888] flex items-center gap-1.5">
              <MessageSquare size={13} />
              <span>Discussion & Feedback</span>
            </h3>

            <div className="space-y-2 mb-3">
              {task.comments?.length === 0 ? (
                <div className="p-4 text-center text-[#888888] italic">
                  No comments yet. Start the thread below.
                </div>
              ) : (
                task.comments?.map((c: any) => (
                  <div key={c.id} className="p-3 rounded-lg bg-[#FAFAF9] dark:bg-[#181818] border border-[#EAEAEA] dark:border-[#303030] space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-neutral-800 dark:text-neutral-200">
                        {c.user?.name}
                      </span>
                      <span className="text-[10px] text-[#888888]">
                        {formatDate(c.createdAt, "MMM d, h:mm a")}
                      </span>
                    </div>
                    <p className="text-neutral-700 dark:text-neutral-300 leading-relaxed">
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
                className="flex-1 px-3 py-2 text-xs rounded-lg border border-[#EAEAEA] dark:border-[#333333] bg-[#FAFAF9] dark:bg-[#191919] focus:outline-none focus:border-[#202020] dark:focus:border-white"
              />
              <button
                type="submit"
                className="px-3.5 py-2 rounded-lg bg-[#202020] text-white dark:bg-white dark:text-[#202020] text-xs font-medium hover:opacity-90"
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
