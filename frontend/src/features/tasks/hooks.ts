"use client";

import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { TASK_STATUS } from "@/lib/meta";
import type { TaskDetail, TaskStatus } from "@/lib/types";

export function useTaskPeek() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const open = useCallback(
    (id: number) => {
      const sp = new URLSearchParams(params.toString());
      sp.set("task", String(id));
      router.push(`${pathname}?${sp.toString()}`, { scroll: false });
    },
    [router, pathname, params],
  );
  const close = useCallback(() => {
    const sp = new URLSearchParams(params.toString());
    sp.delete("task");
    const q = sp.toString();
    router.push(q ? `${pathname}?${q}` : pathname, { scroll: false });
  }, [router, pathname, params]);
  const raw = params.get("task");
  return { taskId: raw ? Number(raw) : null, open, close };
}

/** Invalidate everything that shows tasks. */
export function useInvalidateTasks() {
  const qc = useQueryClient();
  return useCallback(() => {
    qc.invalidateQueries({ queryKey: ["tasks"] });
    qc.invalidateQueries({ queryKey: ["task"] });
    qc.invalidateQueries({ queryKey: ["projects"] });
    qc.invalidateQueries({ queryKey: ["project"] });
    qc.invalidateQueries({ queryKey: ["dashboard"] });
  }, [qc]);
}

export function useTransition() {
  const invalidate = useInvalidateTasks();
  return useMutation({
    mutationFn: ({ id, status, note }: { id: number; status: TaskStatus; note?: string }) =>
      api.post<TaskDetail>(`/tasks/${id}/transition`, { status, note }),
    onSuccess: (t) => {
      toast.success(`${t.code} → ${TASK_STATUS[t.status].label}`);
      invalidate();
    },
  });
}
