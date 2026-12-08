"use client";

import { Suspense, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { HeadsetIcon, PlusIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { useDebounced, useOnChange } from "@/lib/hooks";
import { fmtSla, TICKET_PRIORITY, type Ticket, type TicketPriority, type TicketSummary } from "@/lib/it";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, Tabs, ViewBar } from "@/components/ui/misc";
import { Figure, Figures } from "@/features/it/common";
import { NewTicketDialog, TicketTable } from "@/features/support/tickets";

export default function SupportPage() {
  return (
    <RequireCapability cap="view_support">
      <Suspense fallback={<Skeleton className="h-96" />}><Support /></Suspense>
    </RequireCapability>
  );
}

const QUEUES: Record<string, { label: string; params: Record<string, string> }> = {
  open: { label: "Open", params: { open: "1" } },
  mine: { label: "Assigned to me", params: { open: "1", assignee: "me" } },
  breached: { label: "SLA missed", params: { open: "1", breached: "1" } },
  at_risk: { label: "Due soon", params: { at_risk: "1" } },
  waiting: { label: "Waiting on client", params: { status: "WAITING" } },
  done: { label: "Resolved & closed", params: { status: "RESOLVED,CLOSED" } },
};
const PAGE = 50;

function Support() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const queue = params.get("q") && QUEUES[params.get("q")!] ? params.get("q")! : "open";
  const setQueue = (v: string) => router.replace(`${pathname}?q=${v}`, { scroll: false });
  const [search, setSearch] = useState("");
  const [priority, setPriority] = useState("");
  const [page, setPage] = useState(1);
  const [raising, setRaising] = useState(false);
  const s = useDebounced(search);
  useOnChange(`${queue}|${s}|${priority}`, () => setPage(1));
  const summary = useQuery({ queryKey: ["tickets", "summary"], queryFn: () => api.get<TicketSummary>("/support/tickets/summary") });
  const list = useQuery({
    queryKey: ["tickets", queue, s, priority, page],
    queryFn: () => api.get<Paginated<Ticket>>("/support/tickets", { ...QUEUES[queue].params, search: s || undefined, priority: priority || undefined, page, page_size: PAGE }),
    placeholderData: (p) => p,
  });
  const sm = summary.data;
  const count = list.data?.count ?? 0;
  return (
    <div>
      <PageHeader icon={<HeadsetIcon />} title="Support" description="Client tickets with response and resolution targets. Missed targets escalate to the department head."
        actions={hasPermission(me, "support.create") && <Button variant="primary" size="sm" onClick={() => setRaising(true)}><PlusIcon /> New ticket</Button>}>
        <Tabs value={queue} onValueChange={setQueue} items={Object.entries(QUEUES).map(([value, q]) => ({
          value, label: sm && value in sm ? `${q.label} ${(sm as unknown as Record<string, number>)[value] || ""}`.trim() : q.label,
        }))} />
      </PageHeader>
      {sm && (
        <Figures className="mb-6">
          <Figure label="Open" value={sm.open} hint={sm.unassigned ? `${sm.unassigned} unassigned` : "All assigned"} />
          <Figure label="SLA missed" value={sm.breached} tone={sm.breached ? "danger" : undefined} hint={(Object.keys(TICKET_PRIORITY) as TicketPriority[]).filter((p) => sm.by_priority[p]).map((p) => `${TICKET_PRIORITY[p].code} ${sm.by_priority[p]}`).join(" · ") || "No open tickets"} />
          <Figure label="Resolved on time (30 days)" value={sm.last_30_days.resolution_sla_met != null ? `${sm.last_30_days.resolution_sla_met}%` : "—"} hint={`${sm.last_30_days.resolved} resolved · ${sm.last_30_days.created} raised`} />
          <Figure label="First reply · CSAT" value={sm.last_30_days.avg_first_response_minutes != null ? fmtSla(sm.last_30_days.avg_first_response_minutes) : "—"} hint={sm.last_30_days.csat ? `CSAT ${sm.last_30_days.csat} / 5` : "No ratings yet"} />
        </Figures>
      )}
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Subject, number or client" />
        <FilterSelect label="Priority" value={priority} onChange={setPriority}>
          <option value="">Any priority</option>
          {(Object.keys(TICKET_PRIORITY) as TicketPriority[]).map((p) => <option key={p} value={p}>{TICKET_PRIORITY[p].code} · {TICKET_PRIORITY[p].label}</option>)}
        </FilterSelect>
        <span className="ml-auto text-[12px] text-subtle tabular">{count} ticket{count === 1 ? "" : "s"}</span>
      </ViewBar>
      {list.isError ? <EmptyState title="Couldn't load tickets" description={errorMessage(list.error)} /> : !list.data ? <Skeleton className="h-80" /> : (
        <>
          <TicketTable tickets={list.data.results} />
          {count > PAGE && (
            <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
              <span className="tabular">{(page - 1) * PAGE + 1}–{Math.min(page * PAGE, count)} of {count}</span>
              <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
              <Button size="sm" variant="ghost" disabled={page * PAGE >= count} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          )}
        </>
      )}
      <NewTicketDialog open={raising} onOpenChange={setRaising} />
    </div>
  );
}
