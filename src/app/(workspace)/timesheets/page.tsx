import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import {
  getTimesheets,
  getOrCreateCurrentTimesheet,
} from "@/lib/timesheets/actions";
import { getTasks } from "@/lib/tasks/actions";
import { TimesheetsView } from "@/components/timesheets/TimesheetsView";
import { Role } from "@prisma/client";

export default async function TimesheetsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const employeeId = user.employeeProfile?.id;

  const [currentTimesheet, allTimesheets, assignedTasks] = await Promise.all([
    employeeId ? getOrCreateCurrentTimesheet(employeeId) : null,
    getTimesheets(),
    employeeId
      ? getTasks({ employeeId })
      : getTasks(), // managers/admins can log time against any task
  ]);

  return (
    <TimesheetsView
      currentTimesheet={currentTimesheet}
      allTimesheets={allTimesheets}
      assignedTasks={assignedTasks}
      currentUser={{
        id: user.id,
        role: user.role,
        name: user.name,
      }}
    />
  );
}

