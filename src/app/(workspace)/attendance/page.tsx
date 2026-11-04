import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect } from "next/navigation";
import { getAttendanceData } from "@/lib/attendance/queries";
import { AttendanceView } from "@/components/attendance/AttendanceView";

export default async function AttendancePage() {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const data = await getAttendanceData();

  return (
    <AttendanceView
      data={data}
      currentUser={{
        id: user.id,
        role: user.role,
        name: user.name,
      }}
    />
  );
}

