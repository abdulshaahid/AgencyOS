import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect, notFound } from "next/navigation";
import { getEmployeeById } from "@/lib/employees/actions";
import { EmployeeProfileView } from "@/components/employees/EmployeeProfileView";
import { Role } from "@prisma/client";

export default async function EmployeeDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { id } = await params;
  const employee = await getEmployeeById(id);
  if (!employee) notFound();

  // If Manager, check authorized scope
  if (user.role === Role.MANAGER) {
    const isSubordinate = employee.reportingManagerId === user.employeeProfile?.id;
    const isSameDept = employee.departmentId === user.employeeProfile?.departmentId;
    if (!isSubordinate && !isSameDept && employee.id !== user.employeeProfile?.id) {
      redirect("/employees");
    }
  }

  // If Employee, can only view own profile or general directory summary
  if (user.role === Role.EMPLOYEE && employee.id !== user.employeeProfile?.id) {
    // Limited view or redirect
  }

  return <EmployeeProfileView employee={employee} />;
}

