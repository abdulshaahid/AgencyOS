import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getClients } from "@/lib/clients/actions";
import { ClientList } from "@/components/clients/ClientList";
import { prisma } from "@/lib/prisma";
import { Role } from "@prisma/client";

export default async function ClientsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const [clients, managers] = await Promise.all([
    getClients(),
    prisma.user.findMany({
      where: { role: { in: [Role.ADMIN, Role.MANAGER] } },
      select: { id: true, name: true, email: true },
    }),
  ]);

  return (
    <ClientList
      clients={clients}
      managers={managers}
      canCreate={user.role === Role.ADMIN || user.role === Role.MANAGER}
    />
  );
}

