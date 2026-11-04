"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth, requireRole } from "@/lib/auth/session";
import { Role } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function getDepartments() {
  await requireAuth();
  return prisma.department.findMany({
    orderBy: { name: "asc" },
    include: {
      head: { select: { id: true, name: true, avatar: true, email: true } },
      _count: {
        select: {
          employees: true,
          tasks: true,
          projects: true,
        },
      },
      employees: {
        include: {
          user: { select: { id: true, name: true, avatar: true } },
        },
      },
      tasks: {
        select: { id: true, status: true, estimatedHours: true },
      },
    },
  });
}

export async function getDepartmentById(id: string) {
  await requireAuth();
  return prisma.department.findUnique({
    where: { id },
    include: {
      head: { select: { id: true, name: true, avatar: true, email: true } },
      employees: {
        include: {
          user: true,
          workLogs: true,
        },
      },
      tasks: {
        include: {
          project: { include: { client: true } },
          assignments: { include: { employee: { include: { user: true } } } },
          workLogs: true,
        },
      },
      projects: {
        include: {
          project: {
            include: { client: true },
          },
        },
      },
    },
  });
}

export async function createDepartmentAction(formData: FormData) {
  await requireRole([Role.ADMIN]);

  const name = (formData.get("name") as string)?.trim();
  const description = (formData.get("description") as string)?.trim();
  const headId = (formData.get("headId") as string)?.trim() || null;

  if (!name) return { error: "Department name is required" };

  const existing = await prisma.department.findUnique({ where: { name } });
  if (existing) return { error: "A department with this name already exists" };

  await prisma.department.create({
    data: {
      name,
      description,
      headId: headId || undefined,
    },
  });

  revalidatePath("/departments");
  return { success: true };
}

