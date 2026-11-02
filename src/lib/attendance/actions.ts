"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { AttendanceStatus, ApprovalStatus, LeaveType } from "@prisma/client";
import { startOfDay, endOfDay } from "date-fns";
import { revalidatePath } from "next/cache";

export async function checkInAction() {
  const user = await requireAuth();
  if (!user.employeeProfile) throw new Error("No employee profile found.");

  const employeeId = user.employeeProfile.id;
  const now = new Date();
  const todayStart = startOfDay(now);
  const todayEnd = endOfDay(now);

  // Check if already checked in today
  const existing = await prisma.attendance.findFirst({
    where: {
      employeeId,
      date: { gte: todayStart, lte: todayEnd },
    },
  });

  if (existing) {
    if (!existing.checkOut) {
      return { error: "You are already checked in for today." };
    } else {
      return { error: "You have already completed your shift check-out today." };
    }
  }

  // Calculate status (e.g. after 9:15 AM is LATE)
  const hour = now.getHours();
  const minute = now.getMinutes();
  const isLate = hour > 9 || (hour === 9 && minute > 15);

  const record = await prisma.attendance.create({
    data: {
      employeeId,
      date: todayStart,
      checkIn: now,
      status: isLate ? AttendanceStatus.LATE : AttendanceStatus.PRESENT,
      notes: isLate ? "Late arrival (after 09:15 AM)" : "On-time arrival",
    },
  });

  revalidatePath("/overview");
  revalidatePath("/attendance");
  return { success: true, record };
}

export async function checkOutAction() {
  const user = await requireAuth();
  if (!user.employeeProfile) throw new Error("No employee profile found.");

  const employeeId = user.employeeProfile.id;
  const now = new Date();
  const todayStart = startOfDay(now);
  const todayEnd = endOfDay(now);

  const active = await prisma.attendance.findFirst({
    where: {
      employeeId,
      date: { gte: todayStart, lte: todayEnd },
      checkOut: null,
    },
  });

  if (!active) {
    return { error: "No active check-in found to check out from." };
  }

  const durationMinutes = Math.round((now.getTime() - active.checkIn.getTime()) / (1000 * 60));

  await prisma.attendance.update({
    where: { id: active.id },
    data: {
      checkOut: now,
      durationMinutes,
    },
  });

  revalidatePath("/overview");
  revalidatePath("/attendance");
  return { success: true };
}

export async function submitLeaveRequestAction(formData: FormData) {
  const user = await requireAuth();
  if (!user.employeeProfile) throw new Error("No employee profile found.");

  const leaveType = formData.get("leaveType") as LeaveType;
  const startDateStr = formData.get("startDate") as string;
  const endDateStr = formData.get("endDate") as string;
  const reason = (formData.get("reason") as string)?.trim();

  if (!leaveType || !startDateStr || !endDateStr || !reason) {
    return { error: "All fields are required." };
  }

  await prisma.leaveRequest.create({
    data: {
      employeeId: user.employeeProfile.id,
      leaveType,
      startDate: new Date(startDateStr),
      endDate: new Date(endDateStr),
      reason,
      status: ApprovalStatus.PENDING,
    },
  });

  revalidatePath("/overview");
  revalidatePath("/attendance");
  return { success: true };
}

