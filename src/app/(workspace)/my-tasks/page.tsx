import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getTasks } from "@/lib/tasks/actions";
import { getProjects } from "@/lib/projects/actions";
import { ProjectWorkspaceView } from "@/components/projects/ProjectWorkspaceView";
import { prisma } from "@/lib/prisma";
import { Role } from "@prisma/client";

export default async function MyTasksPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const employeeId = user.employeeProfile?.id;

  const [tasks, projects, departments, employees] = await Promise.all([
    // If Admin or Manager, show all or filtered; if Employee, show assigned
    user.role === Role.EMPLOYEE && employeeId
      ? getTasks({ employeeId })
      : getTasks(),
    getProjects(),
    prisma.department.findMany({ select: { id: true, name: true } }),
    prisma.employee.findMany({ include: { user: true } }),
  ]);

  return (
    <ProjectWorkspaceView
      projects={projects}
      tasks={tasks}
      departments={departments}
      employees={employees}
      currentUser={{ id: user.id, role: user.role }}
      title="My Tasks & Assignments"
      subtitle={
        user.role === Role.EMPLOYEE
          ? "All active tasks assigned to your workforce profile. Move cards to progress work and submit for manager review."
          : "Work assignments overview. Drag-and-drop cards to manage sprint priorities."
      }
    />
  );
}

