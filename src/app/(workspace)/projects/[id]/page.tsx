import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect, notFound } from "next/navigation";
import { getProjectById, getProjects } from "@/lib/projects/actions";
import { ProjectWorkspaceView } from "@/components/projects/ProjectWorkspaceView";
import { prisma } from "@/lib/prisma";

export default async function ProjectDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { id } = await params;
  const project = await getProjectById(id);
  if (!project) notFound();

  const [allProjects, departments, employees] = await Promise.all([
    getProjects(),
    prisma.department.findMany({ select: { id: true, name: true } }),
    prisma.employee.findMany({ include: { user: true } }),
  ]);

  return (
    <ProjectWorkspaceView
      project={project}
      projects={allProjects}
      tasks={project.tasks}
      departments={departments}
      employees={employees}
      currentUser={{ id: user.id, role: user.role }}
    />
  );
}

