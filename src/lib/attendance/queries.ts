import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { Role } from "@prisma/client";
import { startOfDay, endOfDay, subDays } from "date-fns";

export async function getAttendanceData() {
  const user = await requireAuth();
  const employeeId = user.employeeProfile?.id;
  const now = new Date();
  const todayStart = startOfDay(now);
  const todayEnd = endOfDay(now);

  const [
    todayRecord,
    myHistory,
    allTodayRecords,
    allHistory,
    leaveRequests,
  ] = await Promise.all([
    employeeId
      ? prisma.attendance.findFirst({
          where: {
            employeeId,
            date: { gte: todayStart, lte: todayEnd },
          },
        })
      : null,
    employeeId
      ? prisma.attendance.findMany({
          where: { employeeId },
          orderBy: { date: "desc" },
          take: 30,
        })
      : [],
    prisma.attendance.findMany({
      where: {
        date: { gte: todayStart, lte: todayEnd },
      },
      include: {
        employee: { include: { user: true, department: true } },
      },
    }),
    prisma.attendance.findMany({
      take: 50,
      orderBy: { date: "desc" },
      include: {
        employee: { include: { user: true, department: true } },
      },
    }),
    prisma.leaveRequest.findMany({
      orderBy: { createdAt: "desc" },
      include: {
        employee: { include: { user: true, department: true } },
        reviewedBy: true,
      },
    }),
  ]);

  return {
    todayRecord,
    myHistory,
    allTodayRecords,
    allHistory,
    leaveRequests,
  };
}

