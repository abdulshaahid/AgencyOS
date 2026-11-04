"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth } from "@/lib/auth/session";
import { ApprovalStatus, Role } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function reviewLeaveRequestAction(
  leaveId: string,
  status: ApprovalStatus,
  comment?: string
) {
  const user = await requireAuth();

  if (user.role !== Role.ADMIN && user.role !== Role.MANAGER) {
    throw new Error("FORBIDDEN: Only administrators and managers can review leave requests.");
  }

  const leave = await prisma.leaveRequest.findUnique({
    where: { id: leaveId },
    include: { employee: { include: { user: true } } },
  });

  if (!leave) throw new Error("Leave request not found");

  await prisma.leaveRequest.update({
    where: { id: leaveId },
    data: {
      status,
      reviewedById: user.id,
      reviewedAt: new Date(),
      managerComment: comment || null,
    },
  });

  // Notify employee
  await prisma.notification.create({
    data: {
      userId: leave.employee.user.id,
      title: `Leave Request ${status}`,
      message: `Your ${leave.leaveType} leave request was ${status.toLowerCase()} by ${user.name}.${
        comment ? ` Note: "${comment}"` : ""
      }`,
      link: "/attendance",
      type: "LEAVE",
    },
  });

  revalidatePath("/attendance");
  revalidatePath("/overview");
  return { success: true };
}

