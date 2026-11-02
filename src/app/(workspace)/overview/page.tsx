import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { Role } from "@prisma/client";
import {
  getAdminDashboardData,
  getManagerDashboardData,
  getEmployeeDashboardData,
} from "@/lib/dashboard/queries";
import { AdminDashboard } from "@/components/dashboard/AdminDashboard";
import { ManagerDashboard } from "@/components/dashboard/ManagerDashboard";
import { EmployeeDashboard } from "@/components/dashboard/EmployeeDashboard";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  if (user.role === Role.ADMIN) {
    const adminData = await getAdminDashboardData();
    return <AdminDashboard data={adminData} />;
  }

  if (user.role === Role.MANAGER) {
    const managerData = await getManagerDashboardData(user.id);
    return <ManagerDashboard data={managerData} />;
  }

  // Employee role
  if (!user.employeeProfile) {
    return (
      <div className="p-8 text-center text-xs text-[#888888]">
        No employee profile linked to this user. Please contact your administrator.
      </div>
    );
  }

  const employeeData = await getEmployeeDashboardData(user.employeeProfile.id);
  return <EmployeeDashboard data={employeeData} />;
}
