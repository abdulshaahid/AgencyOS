"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, startOfMonth } from "date-fns";
import { PlusIcon, TargetIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError, errorMessage } from "@/lib/api";
import { MONEY_METRICS, TARGET_METRIC, type SalesTarget } from "@/lib/crm";
import { fmtDate } from "@/lib/format";
import { type KpiDefinition, type KpiUnit, kpiValue } from "@/lib/kpi";
import { useBusinessUnits, useDepartments, useOnChange, usePeoplePicker, useTeams } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Progress } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState, FilterSelect, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { Money } from "@/features/crm/bits";

export function TargetValue({ metric, value, unit }: { metric: string; value: string; unit?: string }) {
  if (unit) return <span className="tabular">{kpiValue(value, unit as KpiUnit)}</span>;
  return MONEY_METRICS.has(metric) ? <Money value={value} /> : <span className="tabular">{Number(value).toLocaleString("en-IN")}</span>;
}

/** Active KPIs a target can point at (only when the KPI engine is on). */
function useKpis(enabled: boolean) {
  return useQuery({ queryKey: ["kpi-definitions", "active"], queryFn: () => api.get<KpiDefinition[]>("/kpi/definitions", { active: "1" }), enabled, staleTime: 5 * 60_000 });
}

const LEVEL: Record<string, string> = { user: "Person", team: "Team", business_unit: "Unit", department: "Department" };

export function Targets() {
  const me = useMe();
  const [level, setLevel] = useState("");
  const [period, setPeriod] = useState(() => format(startOfMonth(new Date()), "yyyy-MM-dd"));
  const [editing, setEditing] = useState<SalesTarget | "new" | null>(null);
  const list = useQuery({
    queryKey: ["targets", level, period],
    queryFn: () => api.get<Paginated<SalesTarget>>("/targets", { level: level || undefined, period_start: period, page_size: 200 }),
    placeholderData: (p) => p,
  });
  const months = Array.from({ length: 12 }, (_, i) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() - 6 + i); return format(d, "yyyy-MM-dd"); });
  const rows = list.data?.results ?? [];
  return (
    <div>
      <ViewBar className="mb-3">
        <FilterSelect label="Period" value={period} onChange={setPeriod}>{months.map((m) => <option key={m} value={m}>{fmtDate(m, "MMMM yyyy")}</option>)}</FilterSelect>
        <FilterSelect label="Level" value={level} onChange={setLevel}><option value="">All levels</option>{Object.entries(LEVEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</FilterSelect>
        {hasPermission(me, "kpi.create") && <Button size="sm" variant="primary" className="ml-auto" onClick={() => setEditing("new")}><PlusIcon /> New target</Button>}
      </ViewBar>
      {!list.data ? <Skeleton className="h-64" /> : !rows.length ? (
        <EmptyState icon={<TargetIcon />} title="No targets for this period" description="Set monthly or quarterly targets for departments, units, teams or people." />
      ) : (
        <Table hide={{ sm: [2, 5] }}>
          <thead><tr><Th>For</Th><Th>Level</Th><Th>Metric</Th><Th align="right">Target</Th><Th align="right">Actual</Th><Th>Achievement</Th></tr></thead>
          <tbody>
            {rows.map((t) => {
              const pct = t.progress.achievement;
              return (
                <Tr key={t.id} onClick={t.can_edit ? () => setEditing(t) : undefined}>
                  <Td className="font-medium">{t.user?.full_name ?? t.team?.name ?? t.business_unit?.name ?? t.department?.name}{t.period === "QUARTER" && <Badge tone="neutral" className="ml-1.5">Quarter</Badge>}</Td>
                  <Td className="text-muted">{LEVEL[t.level] ?? t.level}</Td>
                  <Td>{t.kpi ? t.kpi.name : TARGET_METRIC[t.metric] ?? t.metric}{t.is_baseline && <Badge tone="neutral" className="ml-1.5">Baseline</Badge>}</Td>
                  <Td align="right"><TargetValue metric={t.metric} value={t.target_value} unit={t.kpi?.unit} /></Td>
                  <Td align="right"><TargetValue metric={t.metric} value={t.progress.actual} unit={t.kpi?.unit} /></Td>
                  <Td className="w-48"><span className="flex items-center gap-2"><Progress value={pct ?? 0} tone={pct === null ? "primary" : pct >= 100 ? "good" : pct < 50 ? "warn" : "primary"} className="flex-1" /><span className="w-12 text-right text-[13px] tabular">{pct ?? "—"}{pct !== null && "%"}</span></span></Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
      )}
      <TargetDialog target={editing === "new" ? undefined : editing ?? undefined} defaultPeriod={period} open={!!editing} onOpenChange={(o) => !o && setEditing(null)} />
    </div>
  );
}

function TargetDialog({ target, defaultPeriod, open, onOpenChange }: { target?: SalesTarget; defaultPeriod: string; open: boolean; onOpenChange: (o: boolean) => void }) {
  const me = useMe();
  const qc = useQueryClient();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const teams = useTeams();
  const people = usePeoplePicker();
  const kpis = useKpis(open && !!me.features.kpi);
  const blank = { level: "user", period: "MONTH", period_start: defaultPeriod, metric: "CONVERSIONS", target_value: "", department_id: String(me.department?.id ?? ""), business_unit_id: "", team_id: "", user_id: "", notes: "" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useOnChange(open ? `t-${target?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(target ? {
      level: target.level, period: target.period, period_start: target.period_start, metric: target.kpi ? `kpi:${target.kpi.id}` : target.metric, target_value: target.target_value, notes: target.notes,
      department_id: String(target.department?.id ?? ""), business_unit_id: String(target.business_unit?.id ?? ""), team_id: String(target.team?.id ?? ""), user_id: String(target.user?.id ?? ""),
    } : blank);
  });
  const save = useMutation({
    mutationFn: () => {
      const n = (v: string) => (v ? Number(v) : null);
      const who = f.level === "user" ? { user_id: n(f.user_id) } : f.level === "team" ? { team_id: n(f.team_id) }
        : f.level === "business_unit" ? { department_id: n(f.department_id), business_unit_id: n(f.business_unit_id) } : { department_id: n(f.department_id) };
      const kpi = f.metric.startsWith("kpi:") ? Number(f.metric.slice(4)) : null;
      const body = { period: f.period, period_start: f.period_start, metric: kpi ? "" : f.metric, kpi_id: kpi, target_value: f.target_value, notes: f.notes, ...who };
      return target ? api.patch(`/targets/${target.id}`, { target_value: f.target_value, notes: f.notes, version: target.version }) : api.post("/targets", body);
    },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["targets"] }); onOpenChange(false); },
    onError: (e) => {
      if (e instanceof ApiError && e.body && typeof e.body === "object" && !Array.isArray(e.body)) setErrors(Object.fromEntries(Object.entries(e.body as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v) ? v.join(" ") : String(v)])));
      toast.error(errorMessage(e));
    },
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const locked = !!target;
  const scopeId = f.level === "user" ? f.user_id : f.level === "team" ? f.team_id : f.level === "business_unit" ? f.business_unit_id : f.department_id;
  const suggest = useQuery({
    queryKey: ["kpi-baseline", f.metric, f.level, scopeId],
    queryFn: () => api.get<{ suggested_monthly_target: string | null }>(`/kpi/definitions/${f.metric.slice(4)}/baseline`, { level: f.level, id: scopeId || undefined }),
    enabled: false,
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={target ? "Edit target" : "New target"}
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="target-form" loading={save.isPending}>Save</Button></>}>
      <form id="target-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="For a"><Select disabled={locked} value={f.level} onChange={set("level")}>{Object.entries(LEVEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        {f.level === "user" && <Field label="Person" error={errors.user_id}><Select disabled={locked} value={f.user_id} onChange={set("user_id")}><option value="">Choose…</option>{(people.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</Select></Field>}
        {f.level === "team" && <Field label="Team" error={errors.team_id}><Select disabled={locked} value={f.team_id} onChange={set("team_id")}><option value="">Choose…</option>{(teams.data ?? []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select></Field>}
        {(f.level === "department" || f.level === "business_unit") && <Field label="Department" error={errors.department_id}><Select disabled={locked} value={f.department_id} onChange={set("department_id")}>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>}
        {f.level === "business_unit" && <Field label="Unit" error={errors.business_unit_id}><Select disabled={locked} value={f.business_unit_id} onChange={set("business_unit_id")}><option value="">Choose…</option>{(units.data ?? []).filter((u) => String(u.department_id) === f.department_id).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></Field>}
        <Field label="Metric" error={errors.metric}>
          <Select disabled={locked} value={f.metric} onChange={set("metric")}>
            <optgroup label="Sales metrics">{Object.entries(TARGET_METRIC).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup>
            {(kpis.data ?? []).length > 0 && <optgroup label="KPIs">{(kpis.data ?? []).map((k) => <option key={k.id} value={`kpi:${k.id}`}>{k.name}{k.department_name ? ` · ${k.department_name}` : ""}</option>)}</optgroup>}
          </Select>
        </Field>
        <Field label="Period"><Select disabled={locked} value={f.period} onChange={set("period")}><option value="MONTH">Monthly</option><option value="QUARTER">Quarterly</option></Select></Field>
        <Field label="Starting" error={errors.period_start}><Input disabled={locked} type="date" value={f.period_start} onChange={set("period_start")} /></Field>
        <Field label="Target" required error={errors.target_value} hint={suggest.data?.suggested_monthly_target ? `Last 90 days suggest ${Number(suggest.data.suggested_monthly_target).toLocaleString("en-IN")} a month` : undefined}>
          <div className="flex gap-1.5">
            <Input type="number" min="1" value={f.target_value} onChange={set("target_value")} />
            {f.metric.startsWith("kpi:") && !locked && <Button type="button" variant="ghost" loading={suggest.isFetching} onClick={() => suggest.refetch().then((r) => { const v = r.data?.suggested_monthly_target; if (v) setF((s) => ({ ...s, target_value: String(f.period === "QUARTER" ? Number(v) * 3 : Number(v)) })); })}>Suggest</Button>}
          </div>
        </Field>
        <Field label="Notes" className="sm:col-span-2"><Textarea rows={2} value={f.notes} onChange={set("notes")} /></Field>
        {errors.non_field_errors && <p className="text-[13px] text-danger-fg sm:col-span-2">{errors.non_field_errors}</p>}
      </form>
    </Dialog>
  );
}
