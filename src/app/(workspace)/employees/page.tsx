import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getEmployees } from "@/lib/employees/actions";
import { EmployeeList } from "@/components/employees/EmployeeList";
import { prisma } from "@/lib/prisma";
import { Role } from "@prisma/client";

export default async function EmployeesPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const [employees, departments, managers] = await Promise.all([
    getEmployees(),
    prisma.department.findMany({ select: { id: true, name: true } }),
    prisma.user.findMany({
      where: { role: { in: [Role.ADMIN, Role.MANAGER] } },
      include: { employeeProfile: true },
    }),
  ]);

  return (
    <EmployeeList
      employees={employees}
      departments={departments}
      managers={managers}
      isAdmin={user.role === Role.ADMIN}
    />
  );
}

