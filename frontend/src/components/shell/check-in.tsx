"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { SignInIcon, SignOutIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtTime } from "@/lib/format";
import type { AttendanceRecord } from "@/lib/types";
import { Button } from "@/components/ui/button";

export interface TodayAttendance { record: AttendanceRecord | null; on_leave: boolean; workday_start: string; server_time: string }

export function useTodayAttendance() {
  return useQuery({ queryKey: ["attendance", "today"], queryFn: () => api.get<TodayAttendance>("/attendance/today") });
}

export function useCheckInOut() {
  const qc = useQueryClient();
  const done = () => {
    qc.invalidateQueries({ queryKey: ["attendance"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  };
  const checkIn = useMutation({
    mutationFn: (mode: "OFFICE" | "REMOTE") => api.post<AttendanceRecord>("/attendance/check-in", { mode }),
    onSuccess: (r) => { toast.success(`Checked in at ${fmtTime(r.check_in)}${r.status === "LATE" ? " · marked late" : ""}`); done(); },
  });
  const checkOut = useMutation({
    mutationFn: () => api.post<AttendanceRecord>("/attendance/check-out"),
    onSuccess: (r) => { toast.success(`Checked out at ${fmtTime(r.check_out)}`); done(); },
  });
  return { checkIn, checkOut };
}

/** Quiet top-bar control: "Check in" button, or a live dot with "Check out". */
export function CheckInPill() {
  const { data } = useTodayAttendance();
  const { checkIn, checkOut } = useCheckInOut();
  if (!data || data.on_leave) return null;
  const r = data.record;
  if (!r) {
    return (
      <Button size="sm" variant="primary" loading={checkIn.isPending} onClick={() => checkIn.mutate("OFFICE")}>
        <SignInIcon /> Check in
      </Button>
    );
  }
  if (!r.check_out) {
    return (
      <div className="flex items-center gap-1.5 text-[14px]">
        <span className="hidden items-center gap-1.5 text-muted sm:flex">
          <span className="size-2 rounded-full bg-[var(--c-green)]" />
          In since <span className="text-foreground tabular">{fmtTime(r.check_in)}</span>
        </span>
        <Button size="sm" variant="ghost" loading={checkOut.isPending} onClick={() => checkOut.mutate()} aria-label="Check out">
          <SignOutIcon /> <span className="hidden sm:inline">Check out</span>
        </Button>
      </div>
    );
  }
  return null;
}
