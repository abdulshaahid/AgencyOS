"use server";

import { prisma } from "@/lib/prisma";
import { requireAuth, requireRole } from "@/lib/auth/session";
import { Role } from "@prisma/client";
import { revalidatePath } from "next/cache";

export async function getClients() {
  await requireAuth();

  return prisma.client.findMany({
    orderBy: { createdAt: "desc" },
    include: {
      accountManager: { select: { id: true, name: true, avatar: true } },
      projects: {
        include: {
          tasks: { select: { id: true, status: true, estimatedHours: true } },
        },
      },
    },
  });
}

export async function getClientById(id: string) {
  await requireAuth();

  return prisma.client.findUnique({
    where: { id },
    include: {
      accountManager: true,
      projects: {
        include: {
          projectManager: true,
          tasks: {
            include: {
              assignments: { include: { employee: { include: { user: true } } } },
              workLogs: true,
            },
          },
        },
      },
    },
  });
}

export async function createClientAction(formData: FormData) {
  const user = await requireRole([Role.ADMIN, Role.MANAGER]);

  const name = (formData.get("name") as string)?.trim();
  const companyName = (formData.get("companyName") as string)?.trim();
  const contactPerson = (formData.get("contactPerson") as string)?.trim();
  const email = (formData.get("email") as string)?.trim().toLowerCase();
  const phone = (formData.get("phone") as string)?.trim() || null;
  const website = (formData.get("website") as string)?.trim() || null;
  const address = (formData.get("address") as string)?.trim() || null;
  const notes = (formData.get("notes") as string)?.trim() || null;
  const accountManagerId = (formData.get("accountManagerId") as string)?.trim() || user.id;

  if (!name || !companyName || !contactPerson || !email) {
    return { error: "Client name, company, contact person, and email are required." };
  }

  const existing = await prisma.client.findUnique({ where: { email } });
  if (existing) {
    return { error: "A client with this email already exists." };
  }

  const client = await prisma.client.create({
    data: {
      name,
      companyName,
      contactPerson,
      email,
      phone,
      website,
      address,
      notes,
      accountManagerId,
      status: "ACTIVE",
    },
  });

  revalidatePath("/clients");
  return { success: true, clientId: client.id };
}

