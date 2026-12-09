"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LockIcon, LockOpenIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, fmtRelative } from "@/lib/format";
import type { Period } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfirmDialog, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { FinanceTabs } from "@/features/finance/ui";

export default function PeriodsPage() {
  return <RequireCapability cap="view_finance_company"><Periods /></RequireCapability>;
}

function Periods() {
  const qc = useQueryClient();
  const [target, setTarget] = useState<{ p: Period; action: "close" | "reopen" } | null>(null);
  const canClose = usePermission("finance.approve");
  const q = useQuery({ queryKey: ["fin-periods"], queryFn: () => api.get<Period[]>("/finance/periods") });
  const act = useMutation({
    mutationFn: ({ p, action, note }: { p: Period; action: string; note: string }) => api.post(`/finance/periods/${p.id}/${action}`, action === "close" ? { note } : { reason: note }),
    onSuccess: (_d, v) => { toast.success(v.action === "close" ? "Month closed" : "Month reopened"); setTarget(null); qc.invalidateQueries({ queryKey: ["fin-periods"] }); },
  });
  return (
    <div>
      <PageHeader icon={<LockIcon />} title="Accounting periods" description="Closing a month locks it: nothing can be posted into it until the finance head reopens it.">
        <FinanceTabs />
      </PageHeader>
      {q.isError ? <EmptyState title="Couldn't load periods" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : (
        <Table>
          <thead><tr><Th>Month</Th><Th align="right">Entries</Th><Th>Status</Th><Th>Note</Th><Th /></tr></thead>
          <tbody>
            {q.data.map((p) => (
              <Tr key={p.id}>
                <Td className="font-medium">{fmtDate(p.start, "MMMM yyyy")}</Td>
                <Td align="right" className="tabular text-muted">{p.entries}</Td>
                <Td>{p.status === "CLOSED" ? <Badge tone="neutral">Closed {p.closed_at && fmtRelative(p.closed_at)}</Badge> : <Badge tone="green">Open</Badge>}</Td>
                <Td className="max-w-[280px] truncate text-muted">{p.note || "—"}{p.closed_by && <span className="text-subtle"> · {p.closed_by.full_name}</span>}</Td>
                <Td align="right">{canClose && (p.status === "OPEN"
                  ? <Button variant="ghost" size="sm" onClick={() => setTarget({ p, action: "close" })}><LockIcon /> Close</Button>
                  : <Button variant="ghost" size="sm" onClick={() => setTarget({ p, action: "reopen" })}><LockOpenIcon /> Reopen</Button>)}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <ConfirmDialog open={!!target} onOpenChange={(o) => !o && setTarget(null)}
        title={target ? `${target.action === "close" ? "Close" : "Reopen"} ${fmtDate(target.p.start, "MMMM yyyy")}?` : ""}
        description={target?.action === "close" ? "Check the trial balance and bank reconciliation first. Earlier months must be closed already." : "Reopening lets entries be posted into this month again. It's recorded in the audit log."}
        noteLabel={target?.action === "close" ? "Note (optional)" : "Reason"} noteRequired={target?.action === "reopen"} danger={target?.action === "reopen"}
        confirmLabel={target?.action === "close" ? "Close month" : "Reopen"} loading={act.isPending}
        onConfirm={(note) => target && act.mutate({ ...target, note })} />
    </div>
  );
}
