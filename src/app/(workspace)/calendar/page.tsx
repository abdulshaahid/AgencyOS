import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getTasks } from "@/lib/tasks/actions";
import { TaskCalendarView } from "@/components/tasks/TaskCalendarView";

export default async function CalendarPage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const tasks = await getTasks();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-[#202020] dark:text-neutral-100">
          Operations & Deadlines Calendar
        </h1>
        <p className="text-xs text-[#888888] mt-1">
          Visual schedule of project milestones, deliverable deadlines, and sprint targets.
        </p>
      </div>

      <TaskCalendarView
        tasks={tasks}
        currentUser={{ id: user.id, role: user.role }}
      />
    </div>
  );
}

