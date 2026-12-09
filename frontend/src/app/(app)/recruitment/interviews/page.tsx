"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { CalendarIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, isoDate } from "@/lib/format";
import { INTERVIEW_MODE, INTERVIEW_RESULT, type Interview } from "@/lib/recruitment";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { EmptyState, PageHeader, Segmented, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { SectionTabs } from "@/features/recruitment/nav";

export default function InterviewsPage() {
  return <RequireCapability cap="view_recruitment"><Interviews /></RequireCapability>;
}

/** The interview agenda: upcoming by default, or what happened in the last 30 days. */
function Interviews() {
  const [view, setView] = useState<"upcoming" | "past">("upcoming");
  const today = new Date();
  const range = view === "upcoming"
    ? { from: isoDate(today), to: isoDate(new Date(today.getTime() + 60 * 86400000)) }
    : { from: isoDate(new Date(today.getTime() - 30 * 86400000)), to: isoDate(today) };
  const q = useQuery({ queryKey: ["interviews", view], queryFn: () => api.get<Paginated<Interview>>("/recruitment/interviews", { ...range, page_size: 200, ordering: view === "upcoming" ? "scheduled_at" : "-scheduled_at" }) });
  const rows = (q.data?.results ?? []).slice().sort((a, b) => (view === "upcoming" ? 1 : -1) * a.scheduled_at.localeCompare(b.scheduled_at));
  return (
    <div>
      <PageHeader icon={<CalendarIcon />} title="Interviews" description="Interviews across the candidates you can see. Recruiters are notified when one is scheduled.">
        <SectionTabs section="recruitment" />
      </PageHeader>
      <div className="mb-3"><Segmented value={view} onChange={setView} options={[{ value: "upcoming", label: "Upcoming" }, { value: "past", label: "Last 30 days" }]} /></div>
      {q.isError ? <EmptyState title="Couldn't load interviews" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<CalendarIcon />} title={view === "upcoming" ? "Nothing scheduled" : "No interviews in the last 30 days"} />
      ) : (
        <Table hide={{ sm: [3, 4] }}>
          <thead><tr><Th>When</Th><Th>Candidate</Th><Th>Vacancy</Th><Th>Round</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((i) => (
              <Tr key={i.id}>
                <Td className="tabular whitespace-nowrap">{fmtDate(i.scheduled_at, "EEE d MMM, h:mm a")}</Td>
                <Td><Link href={`/recruitment/candidates/${i.candidate.id}`} className="font-medium hover:underline">{i.candidate.name}</Link></Td>
                <Td className="text-muted"><Link href={`/recruitment/vacancies/${i.vacancy.id}`} className="hover:underline">{i.vacancy.title}</Link> · {i.vacancy.employer}</Td>
                <Td className="text-muted">{i.title || `Round ${i.round}`} · {INTERVIEW_MODE[i.mode]}</Td>
                <Td>{i.status === "SCHEDULED" ? <Badge tone="blue">Scheduled</Badge> : i.status === "COMPLETED" ? <Badge tone={i.result === "PASSED" ? "green" : i.result === "FAILED" ? "red" : "slate"}>{INTERVIEW_RESULT[i.result]}</Badge> : <Badge>{i.status === "NO_SHOW" ? "No-show" : "Cancelled"}</Badge>}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
