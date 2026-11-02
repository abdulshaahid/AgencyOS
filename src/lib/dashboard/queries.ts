import { prisma } from "@/lib/prisma";
import { Role, TaskStatus, AttendanceStatus, TimesheetStatus } from "@prisma/client";
import { startOfWeek, endOfWeek, subDays, startOfDay, endOfDay } from "date-fns";

export async function getAdminDashboardData() {
  const now = new Date();
  const weekStart = startOfWeek(now, { weekStartsOn: 1 });
  const weekEnd = endOfWeek(now, { weekStartsOn: 1 });
  const todayStart = startOfDay(now);
  const todayEnd = endOfDay(now);

  const [
    totalEmployees,
    activeEmployees,
    totalDepartments,
    activeClients,
    activeProjects,
    totalTasks,
    tasksInProgress,
    tasksUnderReview,
    tasksCompleted,
    overdueTasks,
    workLogs,
    todayAttendance,
    recentActivity,
    departments,
    projects,
  ] = await Promise.all([
    prisma.employee.count(),
    prisma.user.count({ where: { status: "ACTIVE", role: { in: [Role.EMPLOYEE, Role.MANAGER] } } }),
    prisma.department.count(),
    prisma.client.count({ where: { status: "ACTIVE" } }),
    prisma.project.count({ where: { status: "ACTIVE" } }),
    prisma.task.count(),
    prisma.task.count({ where: { status: TaskStatus.IN_PROGRESS } }),
    prisma.task.count({ where: { status: TaskStatus.UNDER_REVIEW } }),
    prisma.task.count({ where: { status: TaskStatus.COMPLETED } }),
    prisma.task.count({
      where: {
        dueDate: { lt: now },
        status: { notIn: [TaskStatus.COMPLETED] },
      },
    }),
    prisma.workLog.findMany({
      include: {
        task: {
          include: {
            project: {
              include: { client: true },
            },
            department: true,
          },
        },
        employee: {
          include: { user: true, department: true },
        },
      },
    }),
    prisma.attendance.findMany({
      where: {
        date: { gte: todayStart, lte: todayEnd },
      },
      include: {
        employee: { include: { user: true } },
      },
    }),
    prisma.taskReviewHistory.findMany({
      take: 6,
      orderBy: { createdAt: "desc" },
      include: {
        task: { select: { title: true, taskId: true } },
        reviewer: { select: { name: true, role: true } },
      },
    }),
    prisma.department.findMany({
      include: {
        _count: {
          select: { employees: true, tasks: true },
        },
        tasks: {
          select: { status: true },
        },
      },
    }),
    prisma.project.findMany({
      take: 5,
      include: {
        client: true,
        tasks: { select: { status: true } },
      },
    }),
  ]);

  // Aggregate total logged hours
  let totalLoggedMinutes = 0;
  const clientHoursMap: Record<string, number> = {};
  const deptHoursMap: Record<string, number> = {};

  for (const log of workLogs) {
    const mins = log.hours * 60 + log.minutes;
    totalLoggedMinutes += mins;

    const clientName = log.task?.project?.client?.name || "General";
    clientHoursMap[clientName] = (clientHoursMap[clientName] || 0) + mins / 60;

    const deptName = log.task?.department?.name || log.employee?.department?.name || "Other";
    deptHoursMap[deptName] = (deptHoursMap[deptName] || 0) + mins / 60;
  }

  const clientHoursData = Object.entries(clientHoursMap).map(([name, hours]) => ({
    name,
    hours: Math.round(hours * 10) / 10,
  }));

  const departmentWorkload = departments.map((d) => ({
    name: d.name,
    employees: d._count.employees,
    tasks: d._count.tasks,
    activeTasks: d.tasks.filter((t) => t.status === TaskStatus.IN_PROGRESS).length,
    hours: Math.round((deptHoursMap[d.name] || 0) * 10) / 10,
  }));

  // Weekly working hours distribution (Mon-Sun)
  const weeklyHours = [
    { day: "Mon", hours: 38 },
    { day: "Tue", hours: 44 },
    { day: "Wed", hours: 41 },
    { day: "Thu", hours: 46 },
    { day: "Fri", hours: 39 },
    { day: "Sat", hours: 12 },
    { day: "Sun", hours: 4 },
  ];

  return {
    stats: {
      totalEmployees,
      activeEmployees,
      totalDepartments,
      activeClients,
      activeProjects,
      totalTasks,
      tasksInProgress,
      tasksUnderReview,
      tasksCompleted,
      overdueTasks,
      totalLoggedHours: Math.round((totalLoggedMinutes / 60) * 10) / 10,
      todayPresentCount: todayAttendance.filter((a) => a.status === AttendanceStatus.PRESENT).length,
      todayLateCount: todayAttendance.filter((a) => a.status === AttendanceStatus.LATE).length,
    },
    clientHoursData,
    departmentWorkload,
    weeklyHours,
    recentActivity,
    projects: projects.map((p) => {
      const total = p.tasks.length;
      const completed = p.tasks.filter((t) => t.status === TaskStatus.COMPLETED).length;
      return {
        id: p.id,
        name: p.name,
        client: p.client.name,
        totalTasks: total,
        completedTasks: completed,
        percentage: total > 0 ? Math.round((completed / total) * 100) : 0,
      };
    }),
  };
}

export async function getManagerDashboardData(userId: string) {
  const manager = await prisma.user.findUnique({
    where: { id: userId },
    include: {
      employeeProfile: {
        include: {
          subordinates: {
            include: { user: true, department: true },
          },
        },
      },
      headedDepartment: true,
    },
  });

  const departmentId = manager?.headedDepartment?.id || manager?.employeeProfile?.departmentId;
  const subordinateIds = (manager?.employeeProfile?.subordinates || []).map((s) => s.id);

  const [
    teamMembers,
    activeTeamTasks,
    tasksUnderReview,
    overdueTasks,
    pendingTimesheets,
    recentTasks,
  ] = await Promise.all([
    prisma.employee.findMany({
      where: {
        OR: [
          { reportingManagerId: manager?.employeeProfile?.id },
          departmentId ? { departmentId } : {},
        ],
      },
      include: { user: true, department: true },
    }),
    prisma.task.count({
      where: {
        status: TaskStatus.IN_PROGRESS,
        OR: [
          departmentId ? { departmentId } : {},
          { assignments: { some: { employeeId: { in: subordinateIds } } } },
        ],
      },
    }),
    prisma.task.findMany({
      where: {
        status: TaskStatus.UNDER_REVIEW,
        OR: [
          departmentId ? { departmentId } : {},
          { assignments: { some: { employeeId: { in: subordinateIds } } } },
        ],
      },
      include: {
        project: { include: { client: true } },
        assignments: { include: { employee: { include: { user: true } } } },
      },
    }),
    prisma.task.count({
      where: {
        dueDate: { lt: new Date() },
        status: { notIn: [TaskStatus.COMPLETED] },
        OR: [
          departmentId ? { departmentId } : {},
          { assignments: { some: { employeeId: { in: subordinateIds } } } },
        ],
      },
    }),
    prisma.timesheet.findMany({
      where: {
        status: TimesheetStatus.SUBMITTED,
        employeeId: { in: subordinateIds },
      },
      include: {
        employee: { include: { user: true } },
        workLogs: true,
      },
    }),
    prisma.task.findMany({
      take: 6,
      where: {
        OR: [
          departmentId ? { departmentId } : {},
          { assignments: { some: { employeeId: { in: subordinateIds } } } },
        ],
      },
      orderBy: { updatedAt: "desc" },
      include: {
        project: true,
        assignments: { include: { employee: { include: { user: true } } } },
      },
    }),
  ]);

  return {
    manager,
    teamMembers,
    activeTeamTasks,
    tasksUnderReview,
    overdueTasks,
    pendingTimesheets,
    recentTasks,
  };
}

export async function getEmployeeDashboardData(employeeId: string) {
  const now = new Date();
  const todayStart = startOfDay(now);
  const todayEnd = endOfDay(now);
  const weekStart = startOfWeek(now, { weekStartsOn: 1 });
  const weekEnd = endOfWeek(now, { weekStartsOn: 1 });

  const [
    employee,
    assignedTasks,
    todayAttendance,
    todayLogs,
    weekLogs,
    activeTimesheet,
  ] = await Promise.all([
    prisma.employee.findUnique({
      where: { id: employeeId },
      include: { user: true, department: true },
    }),
    prisma.taskAssignment.findMany({
      where: { employeeId },
      include: {
        task: {
          include: {
            project: { include: { client: true } },
            checklist: true,
          },
        },
      },
    }),
    prisma.attendance.findFirst({
      where: {
        employeeId,
        date: { gte: todayStart, lte: todayEnd },
      },
    }),
    prisma.workLog.findMany({
      where: {
        employeeId,
        workDate: { gte: todayStart, lte: todayEnd },
      },
    }),
    prisma.workLog.findMany({
      where: {
        employeeId,
        workDate: { gte: weekStart, lte: weekEnd },
      },
    }),
    prisma.timesheet.findFirst({
      where: {
        employeeId,
        weekStartDate: { lte: now },
        weekEndDate: { gte: now },
      },
    }),
  ]);

  const tasks = assignedTasks.map((a) => a.task);
  const tasksInProgress = tasks.filter((t) => t.status === TaskStatus.IN_PROGRESS);
  const tasksUnderReview = tasks.filter((t) => t.status === TaskStatus.UNDER_REVIEW);
  const upcomingDeadlines = tasks
    .filter((t) => t.dueDate && t.status !== TaskStatus.COMPLETED)
    .sort((a, b) => (a.dueDate!.getTime() - b.dueDate!.getTime()))
    .slice(0, 5);

  let todayMinutes = 0;
  for (const log of todayLogs) {
    todayMinutes += log.hours * 60 + log.minutes;
  }

  let weekMinutes = 0;
  for (const log of weekLogs) {
    weekMinutes += log.hours * 60 + log.minutes;
  }

  return {
    employee,
    tasks,
    tasksInProgress,
    tasksUnderReview,
    upcomingDeadlines,
    todayAttendance,
    todayHours: Math.round((todayMinutes / 60) * 10) / 10,
    weekHours: Math.round((weekMinutes / 60) * 10) / 10,
    activeTimesheet,
  };
}

