import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getReportsData } from "@/lib/reports/queries";
import { ReportsView } from "@/components/reports/ReportsView";
import { Role } from "@prisma/client";

export default async function ReportsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  if (user.role === Role.EMPLOYEE) {
    redirect("/overview");
  }

  const data = await getReportsData();

  return <ReportsView data={data} />;
}

