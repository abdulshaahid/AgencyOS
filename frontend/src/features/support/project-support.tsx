"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PlusIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import type { Ticket } from "@/lib/it";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated, Project } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { FilterSelect, Skeleton, ViewBar } from "@/components/ui/misc";
import { NewTicketDialog, TicketTable } from "./tickets";

/** A project's support tickets (maintenance period and after go-live). */
export function ProjectSupport({ project }: { project: Project }) {
  const me = useMe();
  const [status, setStatus] = useState("open");
  const [raising, setRaising] = useState(false);
  const q = useQuery({
    queryKey: ["tickets", "project", project.id, status],
    queryFn: () => api.get<Paginated<Ticket>>("/support/tickets", { project: project.id, ...(status === "open" ? { open: 1 } : status ? { status } : {}), page_size: 100 }),
  });
  return (
    <div>
      {project.maintenance_until && (
        <Callout className="mb-4">Under maintenance until {fmtDate(project.maintenance_until)}: tickets use the maintenance contract&apos;s SLA.</Callout>
      )}
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="open">Open</option><option value="RESOLVED,CLOSED">Resolved & closed</option><option value="">All</option></FilterSelect>
        {hasPermission(me, "support.create") && <Button size="sm" variant="primary" className="ml-auto" onClick={() => setRaising(true)}><PlusIcon /> New ticket</Button>}
      </ViewBar>
      {!q.data ? <Skeleton className="h-40" /> : <TicketTable tickets={q.data.results} showProject={false} />}
      <NewTicketDialog open={raising} onOpenChange={setRaising} defaults={{ project_id: project.id }} />
    </div>
  );
}
