import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getProjects } from "@/lib/projects/actions";
import { getTasks } from "@/lib/tasks/actions";
import { ProjectWorkspaceView } from "@/components/projects/ProjectWorkspaceView";
import { prisma } from "@/lib/prisma";
import { Role } from "@prisma/client";

export default async function ProjectsPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const [projects, tasks, departments, employees] = await Promise.all([
    getProjects(),
    getTasks(),
    prisma.department.findMany({ select: { id: true, name: true } }),
    prisma.employee.findMany({
      include: { user: true },
    }),
  ]);

  return (
    <ProjectWorkspaceView
      projects={projects}
      tasks={tasks}
      departments={departments}
      employees={employees}
      currentUser={{ id: user.id, role: user.role }}
      title="Company Projects & Tasks"
      subtitle="Complete cross-departmental operations tracking across Board, Table, and Calendar views."
    />
  );
}

