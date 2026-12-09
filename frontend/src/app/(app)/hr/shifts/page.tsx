"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ClockIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { errorMessage, api } from "@/lib/api";
import { type Shift, WEEKDAYS } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { HrTabs, ShiftDialog, useShifts } from "@/features/hr/ui";

export default function ShiftsPage() {
  return <RequireCapability cap="view_hr"><Shifts /></RequireCapability>;
}

function Shifts() {
  const me = useMe();
  const qc = useQueryClient();
  const canEdit = hasPermission(me, "hr.edit", "all");
  const q = useShifts();
  const [editing, setEditing] = useState<Shift | "new" | null>(null);
  const [deleting, setDeleting] = useState<Shift | null>(null);
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/hr/shifts/${id}`),
    onSuccess: () => { toast.success("Shift deleted"); setDeleting(null); qc.invalidateQueries({ queryKey: ["hr-shifts"] }); },
  });
  const rows = q.data ?? [];
  return (
    <div>
      <PageHeader icon={<ClockIcon />} title="Shifts" description="Working hours and weekly offs. Attendance marks late arrivals against the person's shift after the grace period."
        actions={canEdit && <Button variant="primary" onClick={() => setEditing("new")}><PlusIcon /> New shift</Button>}>
        <HrTabs />
      </PageHeader>
      {q.isError ? <EmptyState title="Couldn't load shifts" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-40" /> : rows.length === 0 ? <EmptyState icon={<ClockIcon />} title="No shifts yet" /> : (
        <Table hide={{ sm: [2] }}>
          <thead><tr><Th>Shift</Th><Th>Hours</Th><Th>Grace</Th><Th>Weekly offs</Th>{canEdit && <Th />}</tr></thead>
          <tbody>{rows.map((s) => (
            <Tr key={s.id} onClick={canEdit ? () => setEditing(s) : undefined}>
              <Td className="font-medium">{s.name} {s.is_default && <Badge tone="blue" className="ml-1">Default</Badge>}{!s.is_active && <Badge className="ml-1">Not in use</Badge>}</Td>
              <Td className="tabular">{s.start_time.slice(0, 5)}–{s.end_time.slice(0, 5)}</Td>
              <Td className="text-muted">{s.grace_minutes} min</Td>
              <Td className="text-muted">{s.weekly_offs.map((d) => WEEKDAYS[d]).join(", ") || "None"}</Td>
              {canEdit && <Td align="right"><Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setDeleting(s); }}>Delete</Button></Td>}
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <ShiftDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} shift={editing === "new" ? null : editing} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name ?? "shift"}?`} danger confirmLabel="Delete" loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}
