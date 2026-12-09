"use client";

/** Portfolio: every visible open project with delivery health and, for revenue viewers, money (SRS 6.2.6). */
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { BugBeetleIcon, ChartBarIcon, HeadsetIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { fmtShortDate } from "@/lib/format";
import { HEALTH, type Portfolio } from "@/lib/it";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { EmptyState, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { cn } from "@/lib/cn";
import { Figure, Figures, Money, Stars } from "@/features/it/common";

export function PortfolioView({ all }: { all: boolean }) {
  const router = useRouter();
  const q = useQuery({ queryKey: ["portfolio", all], queryFn: () => api.get<Portfolio>("/projects/portfolio", { all: all ? 1 : undefined }) });
  if (!q.data) return <Skeleton className="h-96" />;
  const { summary: s, results } = q.data;
  if (!results.length) return <EmptyState icon={<ChartBarIcon />} title="No projects" />;
  const money = !!s.finance;
  return (
    <div>
      <Figures className="mb-5">
        <Figure label="Health" value={<span className="flex items-baseline gap-2"><span className={cn(s.off_track && "text-danger-fg")}>{s.off_track}</span><span className="text-[13px] font-normal text-muted">off track · {s.at_risk} at risk</span></span>} hint={`${s.active} active of ${s.projects}`} />
        <Figure label="Milestones on time" value={s.on_time_rate != null ? `${s.on_time_rate}%` : "—"} hint={s.client_rating ? <>Client rating <Stars value={s.client_rating} /></> : "No ratings yet"} />
        <Figure label="Open bugs · tickets" value={`${s.open_bugs} · ${s.open_tickets}`} tone={s.breached_tickets ? "danger" : undefined} hint={s.breached_tickets ? `${s.breached_tickets} ticket${s.breached_tickets === 1 ? "" : "s"} past SLA` : "All tickets within SLA"} />
        {money ? (
          <Figure label="Margin" value={<Money value={s.finance!.margin} />} hint={<>{s.finance!.margin_pct != null && `${s.finance!.margin_pct}% · `}<Money value={s.finance!.overdue} /> overdue</>} tone={Number(s.finance!.margin) < 0 ? "danger" : undefined} />
        ) : <Figure label="Projects" value={s.projects} />}
      </Figures>
      <Table hide={{ sm: [2, 4, 5, 6, 7], md: [6, 7] }}>
        <thead><tr><Th>Project</Th><Th>Manager</Th><Th>Health</Th><Th>Milestones</Th><Th>Quality</Th>{money && <><Th align="right">Revenue</Th><Th align="right">Margin</Th><Th align="right">To collect</Th></>}</tr></thead>
        <tbody>
          {results.map((r) => (
            <Tr key={r.id} onClick={() => router.push(`/projects/${r.id}?view=milestones`)}>
              <Td><span className="font-medium">{r.name}</span><span className="block text-[12px] text-muted">{r.client.name}{r.due_date && ` · due ${fmtShortDate(r.due_date)}`}</span></Td>
              <Td><span className="flex items-center gap-1.5 whitespace-nowrap"><Avatar user={r.manager} size="xs" />{r.manager.full_name}</span></Td>
              <Td><Badge tone={HEALTH[r.health].tone}>{HEALTH[r.health].label}</Badge></Td>
              <Td className="text-[13px] tabular whitespace-nowrap">{r.milestones.completed}/{r.milestones.total}{r.milestones.overdue > 0 && <span className="ml-1.5 text-danger-fg">{r.milestones.overdue} late</span>}</Td>
              <Td className="text-[13px] whitespace-nowrap">
                <span className={cn("mr-3 inline-flex items-center gap-1", r.issues.critical_open && "text-danger-fg")}><BugBeetleIcon className="size-3.5" />{r.issues.open}</span>
                <span className={cn("inline-flex items-center gap-1", r.breached_tickets && "text-danger-fg")}><HeadsetIcon className="size-3.5" />{r.open_tickets}</span>
              </Td>
              {money && (
                <>
                  <Td align="right"><Money value={r.finance?.revenue} /></Td>
                  <Td align="right"><Money value={r.finance?.margin} className={cn(Number(r.finance?.margin) < 0 && "text-danger-fg")} />{r.finance?.margin_pct != null && <span className="block text-[12px] text-muted">{r.finance.margin_pct}%</span>}</Td>
                  <Td align="right"><Money value={r.finance?.outstanding} />{Number(r.finance?.overdue) > 0 && <span className="block text-[12px] text-danger-fg"><Money value={r.finance?.overdue} /> overdue</span>}</Td>
                </>
              )}
            </Tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}

/** Department dashboard block: IT delivery health for the department's open projects. */
export function DeliveryBlock({ department }: { department: number }) {
  const router = useRouter();
  const q = useQuery({ queryKey: ["portfolio", "department", department], queryFn: () => api.get<Portfolio>("/projects/portfolio", { department }) });
  if (!q.data || !q.data.results.some((r) => r.milestones.total || r.issues.open || r.open_tickets)) return null;
  const { summary: s, results } = q.data;
  const watch = results.filter((r) => r.health === "OFF_TRACK" || r.health === "AT_RISK" || r.breached_tickets).slice(0, 6);
  return (
    <section className="min-w-0">
      <div className="mb-2 flex h-7 items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-[12px] font-medium text-subtle [&_svg]:size-3.5"><ChartBarIcon />Project delivery</h2>
        <Link href="/projects" className="rounded-md px-1.5 py-0.5 text-[12px] text-subtle hover:bg-hover hover:text-muted">See all</Link>
      </div>
      <Figures className="mb-3">
        <Figure label="Off track · at risk" value={`${s.off_track} · ${s.at_risk}`} tone={s.off_track ? "danger" : undefined} hint={`${s.active} active projects`} />
        <Figure label="Milestones on time" value={s.on_time_rate != null ? `${s.on_time_rate}%` : "—"} />
        <Figure label="Open bugs · tickets" value={`${s.open_bugs} · ${s.open_tickets}`} tone={s.breached_tickets ? "danger" : undefined} hint={s.breached_tickets ? `${s.breached_tickets} past SLA` : undefined} />
        {s.finance ? <Figure label="Overdue from clients" value={<Money value={s.finance.overdue} />} tone={Number(s.finance.overdue) ? "danger" : undefined} hint={<>Margin <Money value={s.finance.margin} /></>} />
          : <Figure label="Client rating" value={s.client_rating ? <Stars value={s.client_rating} /> : "—"} />}
      </Figures>
      {watch.length > 0 && (
        <ul className="flex flex-col">
          {watch.map((r) => (
            <li key={r.id} className="flex cursor-pointer items-center gap-3 border-b border-border py-2 text-[14px] last:border-0 hover:bg-hover" onClick={() => router.push(`/projects/${r.id}?view=milestones`)}>
              <span className="min-w-0 flex-1 truncate">{r.name} <span className="text-muted">· {r.client.name}</span></span>
              {r.milestones.overdue > 0 && <span className="text-[12px] text-danger-fg">{r.milestones.overdue} milestone late</span>}
              {r.breached_tickets > 0 && <span className="text-[12px] text-danger-fg">{r.breached_tickets} SLA missed</span>}
              <Badge tone={HEALTH[r.health].tone}>{HEALTH[r.health].label}</Badge>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
