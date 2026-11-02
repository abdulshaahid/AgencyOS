"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { TimesheetStatus, Role } from "@prisma/client";
import { startOfWeek, endOfWeek, parseISO } from "date-fns";
import { revalidatePath } from "next/cache";

export async function getTimesheets(filter?: {
  employeeId?: string;
  status?: TimesheetStatus;
}) {
  const user = await requireAuth();

  let whereClause: any = {};

  if (user.role === Role.EMPLOYEE) {
    if (!user.employeeProfile) return [];
    whereClause.employeeId = user.employeeProfile.id;
  } else if (user.role === Role.MANAGER) {
    if (filter?.employeeId) {
      whereClause.employeeId = filter.employeeId;
    } else {
      // Subordinates or department
      whereClause.OR = [
        { employee: { reportingManagerId: user.employeeProfile?.id } },
        { employee: { departmentId: user.employeeProfile?.departmentId } },
      ];
    }
  } else if (filter?.employeeId) {
    whereClause.employeeId = filter.employeeId;
  }

  if (filter?.status) {
    whereClause.status = filter.status;
  }

  return prisma.timesheet.findMany({
    where: whereClause,
    orderBy: { weekStartDate: "desc" },
    include: {
      employee: {
        include: { user: true, department: true },
      },
      reviewedBy: {
        select: { id: true, name: true, role: true },
      },
      workLogs: {
        include: {
          task: {
            include: {
              project: { include: { client: true } },
            },
          },
        },
      },
    },
  });
}

export async function getOrCreateCurrentTimesheet(employeeId: string, targetDate?: Date) {
  const date = targetDate || new Date();
  const weekStartDate = startOfWeek(date, { weekStartsOn: 1 });
  const weekEndDate = endOfWeek(date, { weekStartsOn: 1 });

  let timesheet = await prisma.timesheet.findFirst({
    where: {
      employeeId,
      weekStartDate: { lte: date },
      weekEndDate: { gte: date },
    },
    include: {
      workLogs: {
        orderBy: { workDate: "asc" },
        include: {
          task: {
            include: { project: { include: { client: true } } },
          },
        },
      },
    },
  });

  if (!timesheet) {
    timesheet = await prisma.timesheet.create({
      data: {
        employeeId,
        weekStartDate,
        weekEndDate,
        status: TimesheetStatus.DRAFT,
      },
      include: {
        workLogs: {
          include: {
            task: {
              include: { project: { include: { client: true } } },
            },
          },
        },
      },
    });
  }

  return timesheet;
}

export async function logWorkHoursAction(formData: FormData) {
  const user = await requireAuth();
  if (!user.employeeProfile) throw new Error("No employee profile found.");

  const employeeId = user.employeeProfile.id;
  const taskId = (formData.get("taskId") as string)?.trim();
  const workDateStr = formData.get("workDate") as string;
  const hours = parseInt(formData.get("hours") as string, 10) || 0;
  const minutes = parseInt(formData.get("minutes") as string, 10) || 0;
  const description = (formData.get("description") as string)?.trim();

  if (!taskId || !workDateStr || !description) {
    return { error: "Task, work date, and description are required." };
  }

  if (hours === 0 && minutes === 0) {
    return { error: "Please specify duration (hours and/or minutes)." };
  }

  // Security Check: verify task is assigned to this employee (or user is admin/manager)
  const isAssigned = await prisma.taskAssignment.findFirst({
    where: {
      taskId,
      employeeId,
    },
  });

  if (!isAssigned && user.role === Role.EMPLOYEE) {
    return { error: "You can only log hours against tasks assigned to you." };
  }

  const workDate = new Date(workDateStr);

  // Find or create the weekly timesheet for this work date
  const timesheet = await getOrCreateCurrentTimesheet(employeeId, workDate);

  if (timesheet.status === TimesheetStatus.APPROVED) {
    return { error: "Cannot log time to an already APPROVED timesheet period." };
  }

  const log = await prisma.workLog.create({
    data: {
      employeeId,
      taskId,
      workDate,
      hours,
      minutes,
      description,
      timesheetId: timesheet.id,
    },
  });

  revalidatePath("/timesheets");
  revalidatePath("/overview");
  revalidatePath("/projects");
  return { success: true, logId: log.id };
}

export async function submitTimesheetAction(timesheetId: string) {
  const user = await requireAuth();

  const timesheet = await prisma.timesheet.findUnique({
    where: { id: timesheetId },
    include: {
      employee: {
        include: { reportingManager: { include: { user: true } }, user: true },
      },
      workLogs: true,
    },
  });

  if (!timesheet) throw new Error("Timesheet not found");
  if (timesheet.workLogs.length === 0) {
    return { error: "Cannot submit an empty timesheet without work logs." };
  }

  await prisma.timesheet.update({
    where: { id: timesheetId },
    data: {
      status: TimesheetStatus.SUBMITTED,
      submittedAt: new Date(),
    },
  });

  // Notify reporting manager
  const managerUserId = timesheet.employee.reportingManager?.user?.id;
  if (managerUserId) {
    await prisma.notification.create({
      data: {
        userId: managerUserId,
        title: "Timesheet Submitted",
        message: `${timesheet.employee.user.name} submitted weekly timesheet for approval.`,
        link: "/timesheets",
        type: "TIMESHEET",
      },
    });
  }

  revalidatePath("/timesheets");
  revalidatePath("/overview");
  return { success: true };
}

export async function reviewTimesheetAction(
  timesheetId: string,
  status: TimesheetStatus,
  managerComment?: string
) {
  const user = await requireAuth();

  if (user.role !== Role.ADMIN && user.role !== Role.MANAGER) {
    throw new Error("FORBIDDEN: Only administrators and managers can review timesheets.");
  }

  const timesheet = await prisma.timesheet.findUnique({
    where: { id: timesheetId },
    include: { employee: { include: { user: true } } },
  });

  if (!timesheet) throw new Error("Timesheet not found");

  await prisma.timesheet.update({
    where: { id: timesheetId },
    data: {
      status,
      reviewedById: user.id,
      reviewedAt: new Date(),
      managerComment: managerComment || null,
    },
  });

  // Notify employee
  await prisma.notification.create({
    data: {
      userId: timesheet.employee.user.id,
      title: `Timesheet ${status === TimesheetStatus.APPROVED ? "Approved" : "Reviewed"}`,
      message: `Your weekly timesheet was ${status.toLowerCase()} by ${user.name}.${
        managerComment ? ` Note: "${managerComment}"` : ""
      }`,
      link: "/timesheets",
      type: "TIMESHEET",
    },
  });

  revalidatePath("/timesheets");
  revalidatePath("/overview");
  return { success: true };
}
