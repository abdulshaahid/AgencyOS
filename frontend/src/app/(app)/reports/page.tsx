"use client";

import { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { subDays, startOfMonth } from "date-fns";
import { ChartBarIcon, DownloadSimpleIcon } from "@phosphor-icons/react";
import { api, downloadUrl } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtShortDate, isoDate } from "@/lib/format";
import { hasPermission, useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, FilterSelect, PageHeader, Segmented, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { BarSeries, dailySeries } from "@/components/charts/bar-series";

type Report = "time" | "utilization" | "projects" | "attendance";
interface ReportData { columns: { key: string; label: string }[]; rows: Record<string, string | number>[]; total_hours?: number; series?: { date: string; minutes: number }[]; working_days?: number }

const PRESETS = { "7d": "Last 7 days", "30d": "Last 30 days", month: "This month", "90d": "Last 90 days" } as const;

export default function ReportsPage() {
  return <RequireCapability cap="view_reports"><Reports /></RequireCapability>;
}

function Reports() {
  const me = useMe();
  const available: Report[] = me.capabilities.view_projects ? ["time", "utilization", "projects", "attendance"] : ["attendance"];
  const canExport = hasPermission(me, "reports.export");
  const wide = hasPermission(me, "reports.view", "all");
  const [report, setReport] = useState<Report>(available[0]);
  const [preset, setPreset] = useState<keyof typeof PRESETS>("30d");
  const [group, setGroup] = useState("project");
  const today = new Date();
  const from = preset === "7d" ? subDays(today, 6) : preset === "90d" ? subDays(today, 89) : preset === "month" ? startOfMonth(today) : subDays(today, 29);
  const params = { from: isoDate(from), to: isoDate(today), group: report === "time" ? group : undefined };
  const q = useQuery({ queryKey: ["reports", report, params], queryFn: () => api.get<ReportData>(`/reports/${report}`, params) });
  const labels: Record<Report, string> = { time: "Time", utilization: "Utilization", projects: "Projects", attendance: "Attendance" };

  return (
    <div>
      <PageHeader icon={<ChartBarIcon />} title="Reports" description={wide ? "Organisation-wide numbers, computed live from logged data." : "Scoped to the departments, teams and projects you can see."}
        actions={<>
          <Link href="/reports/centre"><Button size="sm">All reports</Button></Link>
          {canExport && <a href={downloadUrl(`/reports/${report}`, { ...params, export: "csv" })}><Button variant="ghost" size="sm"><DownloadSimpleIcon /> Export CSV</Button></a>}
        </>}>
        <Tabs value={report} onValueChange={(v) => setReport(v as Report)} items={available.map((r) => ({ value: r, label: labels[r] }))} />
      </PageHeader>

      <div className="-mt-3 mb-5 flex flex-wrap items-center gap-1.5">
        <Segmented value={preset} onChange={setPreset} options={Object.entries(PRESETS).map(([v, l]) => ({ value: v as keyof typeof PRESETS, label: l }))} />
        {report === "time" && (
          <FilterSelect label="Group by" value={group} onChange={setGroup}>
            <option value="project">Group by project</option>
            <option value="client">Group by client</option>
            <option value="person">Group by person</option>
            <option value="department">Group by department</option>
          </FilterSelect>
        )}
        <span className="ml-auto text-[12px] text-subtle tabular">{fmtShortDate(params.from)} → {fmtShortDate(params.to)}</span>
      </div>

      {!q.data ? <Skeleton className="h-96" /> : (
        <div key={report} className="flex flex-col gap-6 animate-fade">
          {report === "time" && q.data.series && q.data.series.length > 0 && (
            <Card className="p-5">
              <BarSeries title="Hours logged per day" data={dailySeries(q.data.series)} height={220} />
            </Card>
          )}
          {report === "utilization" && q.data.rows.length > 0 && (
            <Card className="p-5">
              <div className="mb-4 flex items-center justify-between gap-3">
                <p className="text-[13px] font-medium text-muted">Logged vs capacity</p>
                <span className="flex items-center gap-3 text-[12px] text-muted">
                  <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-[3px] bg-primary" />Within capacity</span>
                  <span className="flex items-center gap-1.5"><span className="size-2.5 rounded-[3px] bg-warning" />Over</span>
                </span>
              </div>
              <div className="flex flex-col gap-3">
                {q.data.rows.map((r) => {
                  const pct = Number(r.utilization_pct);
                  return (
                    <div key={String(r.name)} className="grid grid-cols-[minmax(0,120px)_1fr_48px] items-center gap-3 text-[14px] sm:grid-cols-[160px_1fr_56px]">
                      <span className="truncate">{r.name}</span>
                      <div className="relative h-2.5 rounded-full bg-background">
                        <div className={cn("h-full rounded-full transition-[width] duration-500", pct > 100 ? "bg-warning" : "bg-primary")} style={{ width: `${Math.min(100, pct)}%` }} title={`${r.logged_hours}h of ${r.capacity_hours}h`} />
                      </div>
                      <span className={cn("text-right font-medium tabular", pct > 100 ? "text-warning" : "text-foreground")}>{pct}%</span>
                    </div>
                  );
                })}
              </div>
            </Card>
          )}
          <div>
            {q.data.rows.length === 0 ? <EmptyState icon={<ChartBarIcon />} title="No data for this period" /> : (
              <Table>
                <thead><tr>{q.data.columns.map((c, i) => <Th key={c.key} align={i === 0 || typeof q.data!.rows[0][c.key] === "string" ? "left" : "right"}>{c.label}</Th>)}</tr></thead>
                <tbody>
                  {q.data.rows.map((r, idx) => (
                    <Tr key={idx}>
                      {q.data!.columns.map((c, i) => (
                        <Td key={c.key} align={i === 0 || typeof r[c.key] === "string" ? "left" : "right"} className={i === 0 ? "font-medium" : undefined}>{r[c.key]}</Td>
                      ))}
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
