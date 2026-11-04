"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { TaskStatus, Priority, Role } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function getTasks(options?: {
  projectId?: string;
  employeeId?: string;
  departmentId?: string;
  status?: TaskStatus;
}) {
  const user = await requireAuth();

  const whereClause: any = {};
  if (options?.projectId) whereClause.projectId = options.projectId;
  if (options?.departmentId) whereClause.departmentId = options.departmentId;
  if (options?.status) whereClause.status = options.status;

  // If employeeId is passed or if user is an employee viewing /my-tasks
  if (options?.employeeId) {
    whereClause.assignments = {
      some: { employeeId: options.employeeId },
    };
  }

  return prisma.task.findMany({
    where: whereClause,
    orderBy: { createdAt: "desc" },
    include: {
      project: {
        include: { client: true },
      },
      department: true,
      createdBy: { select: { id: true, name: true, avatar: true } },
      assignments: {
        include: {
          employee: {
            include: { user: true },
          },
        },
      },
      checklist: {
        orderBy: { sortOrder: "asc" },
      },
      comments: {
        orderBy: { createdAt: "asc" },
        include: { user: true },
      },
      attachments: true,
      reviewHistory: {
        orderBy: { createdAt: "desc" },
        include: { reviewer: true },
      },
      workLogs: true,
    },
  });
}

export async function getTaskById(id: string) {
  await requireAuth();

  return prisma.task.findUnique({
    where: { id },
    include: {
      project: {
        include: { client: true, projectManager: true },
      },
      department: true,
      createdBy: true,
      assignments: {
        include: {
          employee: {
            include: { user: true, department: true },
          },
        },
      },
      checklist: {
        orderBy: { sortOrder: "asc" },
      },
      comments: {
        orderBy: { createdAt: "asc" },
        include: { user: true },
      },
      attachments: true,
      reviewHistory: {
        orderBy: { createdAt: "desc" },
        include: { reviewer: true },
      },
      workLogs: {
        orderBy: { workDate: "desc" },
        include: { employee: { include: { user: true } } },
      },
    },
  });
}

export async function createTaskAction(formData: FormData) {
  const user = await requireAuth();

  const title = (formData.get("title") as string)?.trim();
  const description = (formData.get("description") as string)?.trim();
  const projectId = (formData.get("projectId") as string)?.trim();
  const departmentId = (formData.get("departmentId") as string)?.trim() || null;
  const priority = (formData.get("priority") as Priority) || Priority.MEDIUM;
  const status = (formData.get("status") as TaskStatus) || TaskStatus.BACKLOG;
  const estimatedHours = parseFloat(formData.get("estimatedHours") as string) || 0;
  const startDateStr = formData.get("startDate") as string;
  const dueDateStr = formData.get("dueDate") as string;
  const assigneeEmployeeIds = formData.getAll("assignees") as string[];
  const checklistItems = formData.getAll("checklist") as string[];

  if (!title || !projectId) {
    return { error: "Task title and project are required." };
  }

  // Generate unique task code like TSK-133
  const count = await prisma.task.count();
  const taskId = `TSK-${100 + count + 1}`;

  const task = await prisma.task.create({
    data: {
      taskId,
      title,
      description,
      projectId,
      departmentId: departmentId || undefined,
      priority,
      status,
      estimatedHours,
      startDate: startDateStr ? new Date(startDateStr) : new Date(),
      dueDate: dueDateStr ? new Date(dueDateStr) : null,
      createdById: user.id,
      assignments: {
        create: assigneeEmployeeIds.map((empId) => ({
          employeeId: empId,
        })),
      },
      checklist: {
        create: checklistItems.map((itemTitle, idx) => ({
          title: itemTitle,
          isCompleted: false,
          sortOrder: idx + 1,
        })),
      },
    },
  });

  // Notify assignees
  for (const empId of assigneeEmployeeIds) {
    const emp = await prisma.employee.findUnique({
      where: { id: empId },
      select: { userId: true },
    });
    if (emp && emp.userId !== user.id) {
      await prisma.notification.create({
        data: {
          userId: emp.userId,
          title: "New Task Assigned",
          message: `You were assigned to "${title}" (${taskId}).`,
          link: "/my-tasks",
          type: "TASK",
        },
      });
    }
  }

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, taskId: task.id };
}

export async function updateTaskStatusAction(taskId: string, newStatus: TaskStatus) {
  const user = await requireAuth();

  const task = await prisma.task.findUnique({
    where: { id: taskId },
    include: { assignments: { include: { employee: true } } },
  });

  if (!task) throw new Error("Task not found");

  // Prevent employee from moving to COMPLETED directly (must go to UNDER_REVIEW)
  if (user.role === Role.EMPLOYEE && newStatus === TaskStatus.COMPLETED) {
    throw new Error("Employees cannot approve tasks directly. Please submit for review.");
  }

  const updated = await prisma.task.update({
    where: { id: taskId },
    data: { status: newStatus },
  });

  // If moved to COMPLETED or REVISION_REQUIRED, record in review history
  if (newStatus === TaskStatus.COMPLETED || newStatus === TaskStatus.REVISION_REQUIRED) {
    await prisma.taskReviewHistory.create({
      data: {
        taskId,
        reviewerId: user.id,
        action: newStatus === TaskStatus.COMPLETED ? "APPROVED" : "REVISION_REQUESTED",
        comments: `Status updated to ${newStatus}`,
      },
    });
  }

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, task: updated };
}

export async function updateTaskPropertyAction(taskId: string, field: string, value: any) {
  const user = await requireAuth();

  const validFields = ["title", "description", "priority", "dueDate", "startDate", "estimatedHours", "departmentId"];
  if (!validFields.includes(field)) {
    throw new Error("Invalid property update.");
  }

  let parsedValue = value;
  if (field === "dueDate" || field === "startDate") {
    parsedValue = value ? new Date(value) : null;
  } else if (field === "estimatedHours") {
    parsedValue = parseFloat(value) || 0;
  }

  const updated = await prisma.task.update({
    where: { id: taskId },
    data: {
      [field]: parsedValue,
    },
  });

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, task: updated };
}

export async function addTaskCommentAction(taskId: string, content: string) {
  const user = await requireAuth();
  if (!content.trim()) return { error: "Comment cannot be empty." };

  const comment = await prisma.taskComment.create({
    data: {
      taskId,
      userId: user.id,
      content: content.trim(),
    },
    include: { user: true },
  });

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, comment };
}

export async function toggleTaskChecklistItemAction(itemId: string) {
  await requireAuth();

  const item = await prisma.taskChecklistItem.findUnique({ where: { id: itemId } });
  if (!item) throw new Error("Checklist item not found");

  const updated = await prisma.taskChecklistItem.update({
    where: { id: itemId },
    data: { isCompleted: !item.isCompleted },
  });

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, item: updated };
}

export async function addTaskChecklistItemAction(taskId: string, title: string) {
  await requireAuth();
  if (!title.trim()) return { error: "Title required" };

  const count = await prisma.taskChecklistItem.count({ where: { taskId } });
  const item = await prisma.taskChecklistItem.create({
    data: {
      taskId,
      title: title.trim(),
      sortOrder: count + 1,
      isCompleted: false,
    },
  });

  revalidatePath("/projects");
  revalidatePath("/my-tasks");
  return { success: true, item };
}

