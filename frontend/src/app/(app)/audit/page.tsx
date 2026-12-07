"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarIcon, CaretLeftIcon, CaretRightIcon, CircleHalfIcon, FileTextIcon, ShieldCheckIcon, TargetIcon, UserIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import type { Activity, Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import type { Tone } from "@/lib/meta";

const TYPES = ["task", "project", "client", "user", "department", "timesheet", "leaverequest", "attendancerecord"];
const toneFor = (verb: string): Tone =>
  /approved|created/.test(verb) ? "green" : /deleted|returned|declined|rejected/.test(verb) ? "red" : /submitted|requested/.test(verb) ? "violet" : /login/.test(verb) ? "slate" : "blue";

export default function AuditPage() {
  return <RequireCapability cap="view_audit_log"><Audit /></RequireCapability>;
}

function Audit() {
  const [page, setPage] = useState(1);
  const [type, setType] = useState("");
  const [search, setSearch] = useState("");
  const q = useDebounced(search);
  const list = useQuery({ queryKey: ["audit", page, type, q], queryFn: () => api.get<Paginated<Activity>>("/audit-log", { page, target_type: type, search: q, page_size: 50 }) });
  return (
    <div>
      <PageHeader icon={<ShieldCheckIcon />} title="Audit log" description="Every significant action, who took it, and when.">
        <ViewBar views={
          <FilterSelect label="Object type" value={type} onChange={(v) => { setType(v); setPage(1); }}>
            <option value="">All objects</option>{TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </FilterSelect>
        }>
          <SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="Search actor or target" className="sm:w-56" />
        </ViewBar>
      </PageHeader>
      <div className="-mt-3">
        {!list.data ? <Skeleton className="h-80" /> : list.data.results.length === 0 ? <EmptyState icon={<ShieldCheckIcon />} title="No events" /> : (
          <Table hide={{ sm: [4], md: [5] }}>
            <thead><tr><Th icon={<CalendarIcon />}>When</Th><Th icon={<UserIcon />}>Actor</Th><Th icon={<CircleHalfIcon />}>Action</Th><Th icon={<TargetIcon />}>Target</Th><Th icon={<FileTextIcon />}>Details</Th></tr></thead>
            <tbody>
              {list.data.results.map((a) => (
                <Tr key={a.id}>
                  <Td className="whitespace-nowrap text-muted tabular">{fmtDate(a.created_at, "d MMM, HH:mm")}</Td>
                  <Td className="whitespace-nowrap">{a.actor ? <span className="flex items-center gap-1.5"><Avatar user={a.actor} size="xs" />{a.actor.full_name}</span> : "System"}</Td>
                  <Td><Badge tone={toneFor(a.verb)}>{a.verb}</Badge></Td>
                  <Td className="max-w-64 truncate">{a.target_label}</Td>
                  <Td className="max-w-80 truncate font-mono text-[12px] text-muted">{Object.keys(a.meta).length ? JSON.stringify(a.meta) : ""}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
      {list.data && list.data.pages > 1 && (
        <div className="mt-4 flex items-center justify-end gap-2 text-[14px] text-muted">
          Page {list.data.page} of {list.data.pages}
          <Button size="icon" variant="ghost" aria-label="Previous page" disabled={page <= 1} onClick={() => setPage(page - 1)}><CaretLeftIcon /></Button>
          <Button size="icon" variant="ghost" aria-label="Next page" disabled={page >= list.data.pages} onClick={() => setPage(page + 1)}><CaretRightIcon /></Button>
        </div>
      )}
    </div>
  );
}
