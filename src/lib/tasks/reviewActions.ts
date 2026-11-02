"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { TaskStatus, Role } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function approveTaskAction(taskId: string, comments?: string) {
  const user = await requireAuth();

  if (user.role !== Role.ADMIN && user.role !== Role.MANAGER) {
    throw new Error("FORBIDDEN: Only administrators and managers can approve tasks.");
  }

  const task = await prisma.task.findUnique({
    where: { id: taskId },
    include: {
      assignments: { include: { employee: true } },
    },
  });

  if (!task) throw new Error("Task not found");

  // Prevent employees from approving their own tasks if they are assigned
  const isAssignedToReviewer = task.assignments.some((a) => a.employee.userId === user.id);
  if (isAssignedToReviewer && user.role !== Role.ADMIN) {
    throw new Error("FORBIDDEN: You cannot approve your own assigned tasks.");
  }

  // Update task status to COMPLETED
  const updatedTask = await prisma.task.update({
    where: { id: taskId },
    data: {
      status: TaskStatus.COMPLETED,
    },
  });

  // Record audit history
  await prisma.taskReviewHistory.create({
    data: {
      taskId,
      reviewerId: user.id,
      action: "APPROVED",
      comments: comments || "Task approved by manager.",
    },
  });

  // Notify assigned employees
  for (const a of task.assignments) {
    await prisma.notification.create({
      data: {
        userId: a.employee.userId,
        title: "Task Approved! 🎉",
        message: `Your task "${task.title}" was approved by ${user.name}.`,
        link: "/my-tasks",
        type: "TASK",
      },
    });
  }

  revalidatePath("/overview");
  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true };
}

export async function requestTaskRevisionAction(taskId: string, revisionNotes: string) {
  const user = await requireAuth();

  if (user.role !== Role.ADMIN && user.role !== Role.MANAGER) {
    throw new Error("FORBIDDEN: Only administrators and managers can request revisions.");
  }

  const task = await prisma.task.findUnique({
    where: { id: taskId },
    include: {
      assignments: { include: { employee: true } },
    },
  });

  if (!task) throw new Error("Task not found");

  // Move back to REVISION_REQUIRED
  await prisma.task.update({
    where: { id: taskId },
    data: {
      status: TaskStatus.REVISION_REQUIRED,
    },
  });

  // Add review history & comment
  await prisma.taskReviewHistory.create({
    data: {
      taskId,
      reviewerId: user.id,
      action: "REVISION_REQUESTED",
      comments: revisionNotes,
    },
  });

  await prisma.taskComment.create({
    data: {
      taskId,
      userId: user.id,
      content: `⚠️ Revision requested: ${revisionNotes}`,
    },
  });

  // Notify assigned employees
  for (const a of task.assignments) {
    await prisma.notification.create({
      data: {
        userId: a.employee.userId,
        title: "Revision Requested on Task",
        message: `${user.name} requested revisions on "${task.title}": ${revisionNotes}`,
        link: "/my-tasks",
        type: "TASK",
      },
    });
  }

  revalidatePath("/overview");
  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true };
}

export async function submitTaskForReviewAction(taskId: string, deliverableNotes?: string) {
  const user = await requireAuth();

  const task = await prisma.task.findUnique({
    where: { id: taskId },
    include: {
      project: { include: { projectManager: true } },
      assignments: { include: { employee: true } },
    },
  });

  if (!task) throw new Error("Task not found");

  // Verify that the current user is assigned or is admin/manager
  const isAssigned = task.assignments.some((a) => a.employee.userId === user.id);
  if (!isAssigned && user.role === Role.EMPLOYEE) {
    throw new Error("FORBIDDEN: You can only submit tasks assigned to you.");
  }

  await prisma.task.update({
    where: { id: taskId },
    data: {
      status: TaskStatus.UNDER_REVIEW,
    },
  });

  await prisma.taskReviewHistory.create({
    data: {
      taskId,
      reviewerId: user.id,
      action: "SUBMITTED",
      comments: deliverableNotes || "Deliverable completed and submitted for manager approval.",
    },
  });

  if (deliverableNotes) {
    await prisma.taskComment.create({
      data: {
        taskId,
        userId: user.id,
        content: `Deliverable submission note: ${deliverableNotes}`,
      },
    });
  }

  // Notify project manager or department head
  const managerUserId = task.project?.projectManagerId;
  if (managerUserId && managerUserId !== user.id) {
    await prisma.notification.create({
      data: {
        userId: managerUserId,
        title: "Task Submitted for Review",
        message: `${user.name} submitted "${task.title}" for your approval.`,
        link: "/projects",
        type: "TASK",
      },
    });
  }

  revalidatePath("/overview");
  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true };
}

