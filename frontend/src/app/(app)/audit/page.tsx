"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CalendarIcon, CaretLeftIcon, CaretRightIcon, CircleHalfIcon, DownloadSimpleIcon, FileTextIcon, ShieldCheckIcon, TargetIcon, UserIcon,
} from "@phosphor-icons/react";
import { api, downloadUrl } from "@/lib/api";
import { hasPermission, useMe } from "@/lib/session";
import { Dialog } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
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

const TYPES = ["task", "project", "client", "user", "role", "department", "businessunit", "team", "organisation", "featureflag",
  "customfielddefinition", "timesheet", "leaverequest", "attendancerecord"];

const show = (v: unknown) => (v === null || v === undefined || v === "" ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));

function ChangeList({ changes }: { changes: Activity["changes"] }) {
  const rows = Object.entries(changes ?? {});
  if (rows.length === 0) return null;
  return (
    <div className="flex flex-col gap-0.5">
      {rows.map(([k, [a, b]]) => (
        <div key={k} className="truncate"><span className="text-muted">{k}</span>{" "}<span className="line-through decoration-[var(--border-strong)] text-subtle">{show(a)}</span>{" → "}<span>{show(b)}</span></div>
      ))}
    </div>
  );
}
const toneFor = (verb: string): Tone =>
  /approved|created/.test(verb) ? "green" : /deleted|returned|declined|rejected/.test(verb) ? "red" : /submitted|requested/.test(verb) ? "violet" : /login/.test(verb) ? "slate" : "blue";

export default function AuditPage() {
  return <RequireCapability cap="view_audit_log"><Audit /></RequireCapability>;
}

function Audit() {
  const me = useMe();
  const [page, setPage] = useState(1);
  const [type, setType] = useState("");
  const [search, setSearch] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [open, setOpen] = useState<Activity | null>(null);
  const q = useDebounced(search);
  const filters = { target_type: type, search: q, date_from: from, date_to: to };
  const list = useQuery({ queryKey: ["audit", page, filters], queryFn: () => api.get<Paginated<Activity>>("/audit-log", { page, ...filters, page_size: 50 }) });
  return (
    <div>
      <PageHeader icon={<ShieldCheckIcon />} title="Audit log" description="Every significant action: who, what changed, when and from where. Entries can't be edited or deleted."
        actions={hasPermission(me, "audit.export") && <a href={downloadUrl("/audit-log/export", filters)}><Button variant="ghost" size="sm"><DownloadSimpleIcon /> Export CSV</Button></a>}>
        <ViewBar views={
          <FilterSelect label="Object type" value={type} onChange={(v) => { setType(v); setPage(1); }}>
            <option value="">All objects</option>{TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </FilterSelect>
        }>
          <Input type="date" aria-label="From" value={from} onChange={(e) => { setFrom(e.target.value); setPage(1); }} className="h-7 w-36" />
          <Input type="date" aria-label="To" value={to} onChange={(e) => { setTo(e.target.value); setPage(1); }} className="h-7 w-36" />
          <SearchInput value={search} onChange={(v) => { setSearch(v); setPage(1); }} placeholder="Search actor, record, IP" className="sm:w-56" />
        </ViewBar>
      </PageHeader>
      <div className="-mt-3">
        {!list.data ? <Skeleton className="h-80" /> : list.data.results.length === 0 ? <EmptyState icon={<ShieldCheckIcon />} title="No events" /> : (
          <Table hide={{ sm: [4], md: [5] }}>
            <thead><tr><Th icon={<CalendarIcon />}>When</Th><Th icon={<UserIcon />}>Actor</Th><Th icon={<CircleHalfIcon />}>Action</Th><Th icon={<TargetIcon />}>Target</Th><Th icon={<FileTextIcon />}>Details</Th></tr></thead>
            <tbody>
              {list.data.results.map((a) => (
                <Tr key={a.id} onClick={() => setOpen(a)}>
                  <Td className="whitespace-nowrap text-muted tabular">{fmtDate(a.created_at, "d MMM, HH:mm")}</Td>
                  <Td className="whitespace-nowrap">{a.actor ? <span className="flex items-center gap-1.5"><Avatar user={a.actor} size="xs" />{a.actor.full_name}</span> : "System"}</Td>
                  <Td><Badge tone={toneFor(a.verb)}>{a.verb}</Badge></Td>
                  <Td className="max-w-64 truncate">{a.target_label}</Td>
                  <Td className="max-w-80 text-[12px]">{Object.keys(a.changes ?? {}).length ? <ChangeList changes={a.changes} /> : <span className="block truncate font-mono text-muted">{Object.keys(a.meta).length ? JSON.stringify(a.meta) : ""}</span>}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
      <Dialog open={!!open} onOpenChange={(o) => !o && setOpen(null)} title={open?.verb ?? ""} description={open ? `${open.target_type} #${open.target_id} · ${open.target_label}` : undefined} size="lg">
        {open && (
          <div className="flex flex-col gap-4 text-[14px]">
            <div className="grid grid-cols-[120px_1fr] gap-y-1.5">
              <span className="text-muted">When</span><span className="tabular">{fmtDate(open.created_at, "d MMM yyyy, HH:mm:ss")}</span>
              <span className="text-muted">Actor</span><span>{open.actor?.full_name ?? "System"}</span>
              <span className="text-muted">IP address</span><span className="font-mono text-[13px]">{open.ip ?? "—"}</span>
              <span className="text-muted">Device</span><span className="truncate text-[13px]">{open.user_agent || "—"}</span>
              <span className="text-muted">Request</span><span className="font-mono text-[12px]">{open.request_id || "—"}</span>
            </div>
            {Object.keys(open.changes ?? {}).length > 0 && (
              <div><p className="mb-1 text-[12px] font-medium text-subtle">Changes</p>
                <table className="w-full text-[13px]"><tbody>
                  {Object.entries(open.changes).map(([k, [a, b]]) => (
                    <tr key={k} className="border-b border-[var(--border)] align-top"><td className="py-1 pr-3 text-muted">{k}</td><td className="py-1 pr-3 text-subtle line-through">{show(a)}</td><td className="py-1">{show(b)}</td></tr>
                  ))}
                </tbody></table>
              </div>
            )}
            {Object.keys(open.meta).length > 0 && <div><p className="mb-1 text-[12px] font-medium text-subtle">Details</p><pre className="overflow-x-auto rounded-lg bg-[var(--callout)] p-3 font-mono text-[12px]">{JSON.stringify(open.meta, null, 2)}</pre></div>}
          </div>
        )}
      </Dialog>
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
