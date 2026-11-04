import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getDepartments } from "@/lib/departments/actions";
import { DepartmentList } from "@/components/departments/DepartmentList";
import { prisma } from "@/lib/prisma";
import { Role } from "@prisma/client";

export default async function DepartmentsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const departments = await getDepartments();
  const managers = await prisma.user.findMany({
    where: { role: { in: [Role.ADMIN, Role.MANAGER] } },
    select: { id: true, name: true, email: true },
  });

  return (
    <DepartmentList
      departments={departments}
      managers={managers}
      isAdmin={user.role === Role.ADMIN}
    />
  );
}

