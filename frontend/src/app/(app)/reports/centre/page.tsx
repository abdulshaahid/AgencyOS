"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { startOfMonth } from "date-fns";
import { DownloadSimpleIcon, FileTextIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, downloadUrl, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtDate, fmtRelative, formatINR, isoDate } from "@/lib/format";
import { useBusinessUnits, useDepartments } from "@/lib/hooks";
import { RequireCapability } from "@/components/shell/guard";
import { Crumb } from "@/components/shell/app-shell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

interface Entry { key: string; label: string; group: string; description: string }
interface Col { key: string; label: string; type: "text" | "number" | "money" | "percent" | "date" }
interface Result { label: string; columns: Col[]; rows: Record<string, unknown>[]; totals: Record<string, unknown>; total_rows: number; truncated: boolean; params: Record<string, unknown> }
interface Job { id: number; report: string; label: string; format: string; status: "QUEUED" | "RUNNING" | "DONE" | "FAILED"; rows: number | null; error: string; has_file: boolean; created_at: string }

const JOB_TONE = { QUEUED: "neutral", RUNNING: "blue", DONE: "green", FAILED: "red" } as const;

function cell(v: unknown, t: Col["type"]) {
  if (v === null || v === undefined || v === "") return "—";
  if (t === "money") return formatINR(String(v));
  if (t === "percent") return `${v}%`;
  if (t === "number") return Number(v).toLocaleString("en-IN");
  if (t === "date") return fmtDate(String(v), "d MMM yyyy");
  return String(v);
}

/** Every report the viewer may run, with filters, preview, direct export and background exports. */
export default function ReportCentrePage() {
  return <RequireCapability cap="view_reports"><Centre /></RequireCapability>;
}

function Centre() {
  const qc = useQueryClient();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const cat = useQuery({ queryKey: ["report-catalogue"], queryFn: () => api.get<{ results: Entry[]; can_export: boolean }>("/analytics/reports") });
  const [key, setKey] = useState("");
  const [from, setFrom] = useState(isoDate(startOfMonth(new Date())));
  const [to, setTo] = useState(isoDate(new Date()));
  const [dept, setDept] = useState("");
  const [bu, setBu] = useState("");
  const [interval, setInterval] = useState("month");
  const active = key || cat.data?.results[0]?.key || "";
  const params = { from, to, department: dept || undefined, business_unit: bu || undefined, interval: active === "department" ? interval : undefined };
  const res = useQuery({ queryKey: ["report", active, params], queryFn: () => api.get<Result>(`/analytics/reports/${active}`, params), enabled: !!active, placeholderData: (p) => p });
  const jobs = useQuery({
    queryKey: ["report-jobs"], queryFn: () => api.get<{ results: Job[] }>("/analytics/jobs", { page_size: 10 }),
    refetchInterval: (q) => (q.state.data?.results.some((j) => j.status === "QUEUED" || j.status === "RUNNING") ? 3000 : false),
  });
  const queue = useMutation({
    mutationFn: (format: string) => api.post("/analytics/jobs", { report: active, format, params }),
    onSuccess: () => { toast.success("Building in the background; it appears below when ready"); qc.invalidateQueries({ queryKey: ["report-jobs"] }); },
  });
  const groups = (cat.data?.results ?? []).reduce<Record<string, Entry[]>>((a, r) => ((a[r.group] ??= []).push(r), a), {});
  const entry = cat.data?.results.find((r) => r.key === active);
  const r = res.data;
  const canExport = cat.data?.can_export;
  const big = !!r && r.total_rows > 2000;
  return (
    <div>
      <Crumb label="Report centre" />
      <PageHeader icon={<FileTextIcon />} title="Report centre" description="Department, sales, finance, division and people reports. Every report shows only what you could see in its list." />
      {cat.isError ? <EmptyState title="Couldn't load reports" description={errorMessage(cat.error)} /> : !cat.data ? <Skeleton className="h-64" /> : cat.data.results.length === 0 ? <EmptyState title="No reports available to you" /> : (
        <div className="grid gap-6 lg:grid-cols-[220px_1fr]">
          <nav className="space-y-4">
            {Object.entries(groups).map(([g, items]) => (
              <div key={g}>
                <div className="mb-1 px-2 text-[12px] font-medium text-subtle">{g}</div>
                {items.map((it) => <button key={it.key} type="button" onClick={() => setKey(it.key)} className={cn("block w-full rounded-md px-2 py-1 text-left text-[14px] transition-colors", it.key === active ? "bg-active font-medium" : "text-muted hover:bg-hover")}>{it.label}</button>)}
              </div>
            ))}
          </nav>
          <div className="min-w-0">
            <h2 className="text-[20px] font-semibold">{entry?.label}</h2>
            {entry?.description && <p className="mt-0.5 text-[14px] text-muted">{entry.description}</p>}
            <ViewBar className="mt-3 mb-3">
              <Input type="date" className="w-auto" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From" />
              <span className="text-subtle">to</span>
              <Input type="date" className="w-auto" value={to} onChange={(e) => setTo(e.target.value)} aria-label="To" />
              <FilterSelect label="Department" value={dept} onChange={(v) => { setDept(v); setBu(""); }}><option value="">All departments</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</FilterSelect>
              {dept && <FilterSelect label="Unit" value={bu} onChange={setBu}><option value="">All units</option>{(units.data ?? []).filter((u) => String(u.department_id) === dept).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</FilterSelect>}
              {active === "department" && <FilterSelect label="By" value={interval} onChange={setInterval}><option value="day">Day</option><option value="week">Week</option><option value="month">Month</option></FilterSelect>}
              {canExport && r && (
                <div className="ml-auto flex gap-1">
                  {(["csv", "xlsx", "pdf"] as const).map((f) => big
                    ? <Button key={f} size="sm" variant="ghost" loading={queue.isPending && queue.variables === f} onClick={() => queue.mutate(f)}><DownloadSimpleIcon /> {f.toUpperCase()}</Button>
                    : <a key={f} href={downloadUrl(`/analytics/reports/${active}`, { ...params, export: f })}><Button size="sm" variant="ghost"><DownloadSimpleIcon /> {f.toUpperCase()}</Button></a>)}
                </div>
              )}
            </ViewBar>
            {res.isError ? <EmptyState title="Can't run this report" description={errorMessage(res.error)} /> : !r ? <Skeleton className="h-64" /> : r.rows.length === 0 ? <EmptyState title="No rows for these filters" /> : (
              <>
                <div className={cn("overflow-x-auto", res.isFetching && "opacity-60")}>
                  <Table>
                    <thead><tr>{r.columns.map((c) => <Th key={c.key} align={["money", "number", "percent"].includes(c.type) ? "right" : "left"}>{c.label}</Th>)}</tr></thead>
                    <tbody>{r.rows.map((row, i) => <Tr key={i}>{r.columns.map((c) => <Td key={c.key} align={["money", "number", "percent"].includes(c.type) ? "right" : "left"} className={["money", "number", "percent"].includes(c.type) ? "tabular" : undefined}>{cell(row[c.key], c.type)}</Td>)}</Tr>)}</tbody>
                  </Table>
                </div>
                <p className="mt-2 text-[12px] text-subtle">
                  {r.truncated ? `Showing the first ${r.rows.length} of ${r.total_rows} rows; export for all of them.` : `${r.total_rows} rows.`}
                  {Object.keys(r.totals ?? {}).length > 0 && ` Totals: ${Object.entries(r.totals).map(([k, v]) => `${k.replaceAll("_", " ")} ${typeof v === "string" && /^-?\d+(\.\d+)?$/.test(v) ? formatINR(v) : String(v)}`).join(" · ")}`}
                </p>
              </>
            )}
            {canExport && (jobs.data?.results.length ?? 0) > 0 && (
              <section className="mt-8">
                <h3 className="mb-2 text-[14px] font-semibold">Your exports</h3>
                <Table>
                  <thead><tr><Th>Report</Th><Th>Format</Th><Th>Requested</Th><Th>Status</Th><Th /></tr></thead>
                  <tbody>{jobs.data!.results.map((j) => (
                    <Tr key={j.id}>
                      <Td className="font-medium">{j.label}</Td><Td className="text-muted uppercase">{j.format}</Td><Td className="text-muted">{fmtRelative(j.created_at)}</Td>
                      <Td><Badge tone={JOB_TONE[j.status]}>{j.status === "DONE" ? `Ready · ${j.rows ?? 0} rows` : j.status.toLowerCase()}</Badge>{j.error && <div className="text-[12px] text-danger-fg">{j.error}</div>}</Td>
                      <Td align="right">{j.has_file && <a href={downloadUrl(`/analytics/jobs/${j.id}/download`)}><Button size="sm" variant="ghost"><DownloadSimpleIcon /> Download</Button></a>}</Td>
                    </Tr>
                  ))}</tbody>
                </Table>
              </section>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
