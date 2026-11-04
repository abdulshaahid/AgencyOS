"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth, requireRole } from "@/lib/auth/session";
import { Role, ProjectStatus, Priority } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function getProjects() {
  await requireAuth();

  return prisma.project.findMany({
    orderBy: { createdAt: "desc" },
    include: {
      client: true,
      projectManager: { select: { id: true, name: true, avatar: true } },
      departments: {
        include: { department: true },
      },
      tasks: {
        include: {
          assignments: { include: { employee: { include: { user: true } } } },
          workLogs: true,
          checklist: true,
        },
      },
    },
  });
}

export async function getProjectById(id: string) {
  await requireAuth();

  return prisma.project.findUnique({
    where: { id },
    include: {
      client: true,
      projectManager: true,
      departments: {
        include: { department: true },
      },
      tasks: {
        orderBy: { createdAt: "desc" },
        include: {
          assignments: { include: { employee: { include: { user: true } } } },
          checklist: true,
          workLogs: true,
          comments: { include: { user: true } },
          attachments: true,
          department: true,
        },
      },
    },
  });
}

export async function createProjectAction(formData: FormData) {
  const user = await requireRole([Role.ADMIN, Role.MANAGER]);

  const name = (formData.get("name") as string)?.trim();
  const clientId = (formData.get("clientId") as string)?.trim();
  const description = (formData.get("description") as string)?.trim();
  const projectManagerId = (formData.get("projectManagerId") as string)?.trim() || user.id;
  const priority = (formData.get("priority") as Priority) || Priority.MEDIUM;
  const status = (formData.get("status") as ProjectStatus) || ProjectStatus.ACTIVE;
  const estimatedHours = parseFloat(formData.get("estimatedHours") as string) || 0;
  const budget = parseFloat(formData.get("budget") as string) || 0;
  const startDateStr = formData.get("startDate") as string;
  const deadlineStr = formData.get("deadline") as string;
  const departmentIds = formData.getAll("departments") as string[];

  if (!name || !clientId) {
    return { error: "Project name and client are required." };
  }

  const project = await prisma.project.create({
    data: {
      name,
      clientId,
      description,
      projectManagerId,
      priority,
      status,
      estimatedHours,
      budget,
      startDate: startDateStr ? new Date(startDateStr) : new Date(),
      deadline: deadlineStr ? new Date(deadlineStr) : null,
      departments: {
        create: departmentIds.map((deptId) => ({
          departmentId: deptId,
        })),
      },
    },
  });

  revalidatePath("/projects");
  return { success: true, projectId: project.id };
}

