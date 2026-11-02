import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { WorkspaceShell } from "@/components/layout/WorkspaceShell";
import { getUserNotifications } from "@/lib/notifications/actions";

export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const user = await getCurrentUser();

  if (!user) {
    redirect("/login");
  }

  const notifications = await getUserNotifications();

  return (
    <WorkspaceShell user={user} notifications={notifications}>
      {children}
    </WorkspaceShell>
  );
}
