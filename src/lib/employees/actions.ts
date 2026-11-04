"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth, requireRole, hashPassword } from "@/lib/auth/session";
import { Role, EmploymentStatus, UserStatus } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function getEmployees() {
  const currentUser = await requireAuth();

  // If Manager, they can view their assigned department and subordinates
  let whereClause = {};
  if (currentUser.role === Role.MANAGER) {
    const mgrEmp = currentUser.employeeProfile;
    whereClause = {
      OR: [
        { reportingManagerId: mgrEmp?.id },
        mgrEmp?.departmentId ? { departmentId: mgrEmp.departmentId } : {},
      ],
    };
  }

  return prisma.employee.findMany({
    where: whereClause,
    orderBy: { createdAt: "desc" },
    include: {
      user: {
        select: {
          id: true,
          name: true,
          email: true,
          role: true,
          avatar: true,
          status: true,
        },
      },
      department: true,
      reportingManager: {
        include: { user: { select: { name: true } } },
      },
      taskAssignments: {
        include: {
          task: {
            select: { id: true, status: true },
          },
        },
      },
      workLogs: {
        select: { hours: true, minutes: true },
      },
      attendances: {
        take: 5,
        orderBy: { date: "desc" },
      },
    },
  });
}

export async function getEmployeeById(id: string) {
  await requireAuth();

  return prisma.employee.findUnique({
    where: { id },
    include: {
      user: true,
      department: true,
      reportingManager: {
        include: { user: true },
      },
      taskAssignments: {
        include: {
          task: {
            include: {
              project: { include: { client: true } },
              workLogs: true,
            },
          },
        },
      },
      workLogs: {
        orderBy: { workDate: "desc" },
        include: {
          task: {
            include: { project: true },
          },
        },
      },
      timesheets: {
        orderBy: { weekStartDate: "desc" },
        include: { reviewedBy: true },
      },
      attendances: {
        orderBy: { date: "desc" },
        take: 30,
      },
      leaveRequests: {
        orderBy: { createdAt: "desc" },
        include: { reviewedBy: true },
      },
    },
  });
}

export async function createEmployeeAction(formData: FormData) {
  await requireRole([Role.ADMIN]);

  const name = (formData.get("name") as string)?.trim();
  const email = (formData.get("email") as string)?.trim().toLowerCase();
  const phone = (formData.get("phone") as string)?.trim() || null;
  const designation = (formData.get("designation") as string)?.trim();
  const departmentId = (formData.get("departmentId") as string)?.trim() || null;
  const role = (formData.get("role") as Role) || Role.EMPLOYEE;
  const employmentStatus = (formData.get("employmentStatus") as EmploymentStatus) || EmploymentStatus.FULL_TIME;
  const reportingManagerId = (formData.get("reportingManagerId") as string)?.trim() || null;
  const hourlyRate = parseFloat(formData.get("hourlyRate") as string) || 0;
  const avatar = (formData.get("avatar") as string)?.trim() || null;

  if (!name || !email || !designation) {
    return { error: "Name, email, and designation are required." };
  }

  const existingUser = await prisma.user.findUnique({ where: { email } });
  if (existingUser) {
    return { error: "A user with this email already exists." };
  }

  // Generate unique Employee ID like EMP-012
  const count = await prisma.employee.count();
  const employeeId = `EMP-${String(count + 1).padStart(3, "0")}`;

  const defaultPassword = "password123";
  const passwordHash = await hashPassword(defaultPassword);

  const newUser = await prisma.user.create({
    data: {
      name,
      email,
      passwordHash,
      role,
      avatar,
      status: UserStatus.ACTIVE,
    },
  });

  const newEmployee = await prisma.employee.create({
    data: {
      userId: newUser.id,
      employeeId,
      phone,
      designation,
      departmentId: departmentId || undefined,
      reportingManagerId: reportingManagerId || undefined,
      employmentStatus,
      hourlyRate,
      joiningDate: new Date(),
    },
  });

  revalidatePath("/employees");
  revalidatePath("/overview");
  return { success: true, employeeId: newEmployee.id };
}

