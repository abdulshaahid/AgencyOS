import { prisma } from "@/lib/prisma";
import { requireAuth, requireRole } from "@/lib/auth/session";
import { Role, TaskStatus } from "@prisma/client";

export async function getReportsData(bypassAuthForRole?: "ADMIN" | "MANAGER") {
  if (bypassAuthForRole) {
    if (bypassAuthForRole !== Role.ADMIN && bypassAuthForRole !== Role.MANAGER) throw new Error("FORBIDDEN");
  } else {
    await requireRole([Role.ADMIN, Role.MANAGER]);
  }

  const [
    employees,
    clients,
    projects,
    departments,
    allWorkLogs,
    allTasks,
  ] = await Promise.all([
    prisma.employee.findMany({
      include: {
        user: true,
        department: true,
        taskAssignments: {
          include: { task: true },
        },
        workLogs: true,
        attendances: true,
      },
    }),
    prisma.client.findMany({
      include: {
        projects: {
          include: {
            tasks: {
              include: { workLogs: true },
            },
          },
        },
      },
    }),
    prisma.project.findMany({
      include: {
        client: true,
        projectManager: true,
        tasks: {
          include: { workLogs: true },
        },
      },
    }),
    prisma.department.findMany({
      include: {
        employees: true,
        tasks: {
          include: { workLogs: true },
        },
      },
    }),
    prisma.workLog.findMany({
      include: {
        timesheet: true,
        task: {
          include: { project: { include: { client: true } } },
        },
      },
    }),
    prisma.task.findMany({
      include: {
        workLogs: true,
      },
    }),
  ]);

  // Employee Reports
  const employeeReports = employees.map((emp) => {
    let approvedMinutes = 0;
    let pendingMinutes = 0;

    for (const log of emp.workLogs) {
      const mins = log.hours * 60 + log.minutes;
      if (log.timesheetId) {
        approvedMinutes += mins;
      } else {
        pendingMinutes += mins;
      }
    }

    const assigned = emp.taskAssignments.map((a) => a.task);
    const completed = assigned.filter((t) => t.status === TaskStatus.COMPLETED).length;
    const pending = assigned.filter((t) => t.status !== TaskStatus.COMPLETED).length;
    const now = new Date();
    const overdue = assigned.filter(
      (t) => t.dueDate && new Date(t.dueDate) < now && t.status !== TaskStatus.COMPLETED
    ).length;

    return {
      id: emp.id,
      name: emp.user.name,
      employeeId: emp.employeeId,
      department: emp.department?.name || "General",
      totalHours: Math.round(((approvedMinutes + pendingMinutes) / 60) * 10) / 10,
      approvedHours: Math.round((approvedMinutes / 60) * 10) / 10,
      completedTasks: completed,
      pendingTasks: pending,
      overdueTasks: overdue,
      attendanceDays: emp.attendances.length,
    };
  });

  // Client Reports
  const clientReports = clients.map((c) => {
    const tasks = c.projects.flatMap((p) => p.tasks);
    let totalMinutes = 0;
    for (const t of tasks) {
      for (const log of t.workLogs) {
        totalMinutes += log.hours * 60 + log.minutes;
      }
    }

    return {
      id: c.id,
      name: c.name,
      company: c.companyName,
      totalProjects: c.projects.length,
      activeTasks: tasks.filter((t) => t.status !== TaskStatus.COMPLETED).length,
      completedTasks: tasks.filter((t) => t.status === TaskStatus.COMPLETED).length,
      totalHours: Math.round((totalMinutes / 60) * 10) / 10,
    };
  });

  // Project Reports
  const projectReports = projects.map((p) => {
    let actualMinutes = 0;
    for (const t of p.tasks) {
      for (const log of t.workLogs) {
        actualMinutes += log.hours * 60 + log.minutes;
      }
    }

    const total = p.tasks.length;
    const completed = p.tasks.filter((t) => t.status === TaskStatus.COMPLETED).length;
    const now = new Date();
    const overdue = p.tasks.filter(
      (t) => t.dueDate && new Date(t.dueDate) < now && t.status !== TaskStatus.COMPLETED
    ).length;

    return {
      id: p.id,
      name: p.name,
      client: p.client.name,
      status: p.status,
      estimatedHours: p.estimatedHours || 0,
      actualHours: Math.round((actualMinutes / 60) * 10) / 10,
      totalTasks: total,
      completedTasks: completed,
      overdueTasks: overdue,
      completionRate: total > 0 ? Math.round((completed / total) * 100) : 0,
    };
  });

  // Department Reports
  const departmentReports = departments.map((d) => {
    let totalMinutes = 0;
    for (const t of d.tasks) {
      for (const log of t.workLogs) {
        totalMinutes += log.hours * 60 + log.minutes;
      }
    }

    return {
      id: d.id,
      name: d.name,
      employeeCount: d.employees.length,
      activeTasks: d.tasks.filter((t) => t.status === TaskStatus.IN_PROGRESS).length,
      totalTasks: d.tasks.length,
      totalHours: Math.round((totalMinutes / 60) * 10) / 10,
    };
  });

  return {
    employeeReports,
    clientReports,
    projectReports,
    departmentReports,
  };
}
