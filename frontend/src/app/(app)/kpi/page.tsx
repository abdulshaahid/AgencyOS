"use client";

import { Suspense, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { format, startOfMonth, startOfQuarter } from "date-fns";
import { ArrowDownIcon, ArrowUpIcon, GaugeIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useBusinessUnits, useDepartments, useOnChange, usePeoplePicker, useTeams } from "@/lib/hooks";
import { AGGREGATION, KPI_KIND, KPI_UNIT, type KpiDefinition, type KpiEntry, type KpiKind, type KpiSource, type KpiUnit, kpiValue, type Scorecard } from "@/lib/kpi";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Progress } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select, Textarea } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, Segmented, Skeleton, Tabs, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf, type Errors } from "@/features/it/common";
import { cn } from "@/lib/cn";

export default function KpiPage() {
  return <RequireCapability cap="view_kpi"><Suspense fallback={<Skeleton className="h-64" />}><Kpi /></Suspense></RequireCapability>;
}

function Kpi() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const tab = useSearchParams().get("tab") ?? "scorecard";
  const manage = me.capabilities.manage_kpi;
  const items = [{ value: "scorecard", label: "Scorecard" }, ...(manage ? [{ value: "definitions", label: "Definitions" }, { value: "entries", label: "Manual values" }] : [])];
  return (
    <div>
      <PageHeader icon={<GaugeIcon />} title="KPIs" description="Measured live from records, worked out by formula, or entered each period. Compared with last period and the target set at each level.">
        <Tabs value={tab} onValueChange={(v) => router.replace(`${pathname}?tab=${v}`)} items={items} />
      </PageHeader>
      {tab === "scorecard" && <ScorecardView />}
      {tab === "definitions" && manage && <Definitions />}
      {tab === "entries" && manage && <Entries />}
    </div>
  );
}

type Level = "user" | "team" | "business_unit" | "department" | "company";
const LEVELS: { value: Level; label: string }[] = [
  { value: "user", label: "Person" }, { value: "team", label: "Team" }, { value: "business_unit", label: "Unit" },
  { value: "department", label: "Department" }, { value: "company", label: "Company" },
];

function periodStarts(period: "MONTH" | "QUARTER") {
  const out: string[] = [];
  const d = period === "QUARTER" ? startOfQuarter(new Date()) : startOfMonth(new Date());
  for (let i = 0; i < (period === "QUARTER" ? 6 : 12); i++) {
    const x = new Date(d);
    x.setMonth(d.getMonth() - i * (period === "QUARTER" ? 3 : 1));
    out.push(format(x, "yyyy-MM-dd"));
  }
  return out;
}

/** Level + subject pickers shared by the scorecard and the entry dialog. */
function ScopePicker({ level, id, onLevel, onId, levels = LEVELS }: { level: Level; id: string; onLevel: (l: Level) => void; onId: (v: string) => void; levels?: typeof LEVELS }) {
  const me = useMe();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const teams = useTeams();
  const people = usePeoplePicker();
  const opts: { id: number | string; name: string }[] =
    level === "department" ? depts.data ?? [] : level === "business_unit" ? (units.data ?? []).map((u) => ({ id: u.id, name: u.name })) :
    level === "team" ? (teams.data ?? []).map((t) => ({ id: t.id, name: t.name })) : level === "user" ? [{ id: "", name: "Me" }, ...(people.data ?? []).filter((p) => p.id !== me.id).map((p) => ({ id: p.id, name: p.full_name }))] : [];
  return (
    <>
      <FilterSelect label="Level" value={level} onChange={(v) => { onLevel(v as Level); onId(""); }}>{levels.map((l) => <option key={l.value} value={l.value}>{l.label}</option>)}</FilterSelect>
      {level !== "company" && (
        <FilterSelect label={LEVELS.find((l) => l.value === level)?.label ?? ""} value={id} onChange={onId}>
          {level !== "user" && <option value="">Choose…</option>}
          {opts.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </FilterSelect>
      )}
    </>
  );
}

function ScorecardView() {
  const me = useMe();
  const company = hasPermission(me, "kpi.view", "all");
  const [level, setLevel] = useState<Level>(company ? "company" : "user");
  const [id, setId] = useState(level === "department" ? String(me.department?.id ?? "") : "");
  const [period, setPeriod] = useState<"MONTH" | "QUARTER">("MONTH");
  const [start, setStart] = useState(() => periodStarts("MONTH")[0]);
  const ready = level === "company" || level === "user" || !!id;
  const q = useQuery({
    queryKey: ["kpi-scorecard", level, id, period, start],
    queryFn: () => api.get<Scorecard>("/kpi/scorecard", { level, id: id || undefined, period, start }),
    enabled: ready, placeholderData: (p) => p,
  });
  const levels = company ? LEVELS : LEVELS.filter((l) => l.value !== "company");
  const sc = q.data;
  return (
    <div>
      <ViewBar className="mb-4">
        <ScopePicker level={level} id={id} onLevel={setLevel} onId={setId} levels={levels} />
        <Segmented size="sm" value={period} onChange={(p) => { setPeriod(p); setStart(periodStarts(p)[0]); }} options={[{ value: "MONTH", label: "Month" }, { value: "QUARTER", label: "Quarter" }]} />
        <FilterSelect label="Period" value={start} onChange={setStart}>{periodStarts(period).map((s) => <option key={s} value={s}>{period === "QUARTER" ? `Q from ${fmtDate(s, "MMM yyyy")}` : fmtDate(s, "MMMM yyyy")}</option>)}</FilterSelect>
      </ViewBar>
      {!ready ? <EmptyState title="Choose who to look at" /> : q.isError ? <EmptyState title="Can't show this scorecard" description={errorMessage(q.error)} /> : !sc ? <Skeleton className="h-64" /> : sc.results.length === 0 ? (
        <EmptyState icon={<GaugeIcon />} title="No KPIs on this scorecard" />
      ) : (
        <>
          <p className="mb-3 text-[14px] text-muted">{sc.label} · {fmtDate(sc.start, "d MMM")} – {fmtDate(sc.end, "d MMM yyyy")}{sc.results[0]?.period_elapsed != null && sc.results[0].period_elapsed < 100 && ` · ${sc.results[0].period_elapsed}% of the period gone`}</p>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {sc.results.map((r) => {
              const v = r.value === null ? null : Number(r.value);
              const p = r.previous === null ? null : Number(r.previous);
              const up = v !== null && p !== null && v > p;
              const down = v !== null && p !== null && v < p;
              const good = (up && r.higher_is_better) || (down && !r.higher_is_better);
              const pace = r.achievement !== null && r.period_elapsed ? r.achievement - r.period_elapsed : null;
              return (
                <Card key={r.id} className="flex flex-col p-4">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0 text-[14px] font-medium">{r.name}</div>
                    {r.kind !== "METRIC" && <Badge tone="neutral">{r.kind === "FORMULA" ? "Formula" : "Manual"}</Badge>}
                  </div>
                  <div className="mt-2 flex items-baseline gap-2">
                    <span className="text-[28px] leading-none font-bold tabular">{kpiValue(r.value, r.unit)}</span>
                    {(up || down) && <span className={cn("flex items-center", good ? "text-success" : "text-danger-fg")} aria-label={up ? "up" : "down"}>{up ? <ArrowUpIcon className="size-4" /> : <ArrowDownIcon className="size-4" />}</span>}
                  </div>
                  <div className="mt-1 text-[12px] text-subtle">
                    {r.previous === null ? "No figure last period" : `${sc.period === "QUARTER" ? "Last quarter" : "Last month"} ${kpiValue(r.previous, r.unit)}`}
                  </div>
                  {r.target !== null ? (
                    <div className="mt-3">
                      <div className="mb-1 flex justify-between text-[12px] text-muted">
                        <span>Target {kpiValue(r.target, r.unit)}{r.is_baseline && " (baseline)"}</span>
                        <span className="tabular">{r.achievement ?? "—"}{r.achievement !== null && "%"}</span>
                      </div>
                      <Progress value={Math.min(r.achievement ?? 0, 100)} tone={r.achievement === null ? "primary" : r.achievement >= 100 ? "good" : pace !== null && pace < -15 ? "warn" : "primary"} />
                    </div>
                  ) : <p className="mt-3 text-[12px] text-subtle">No target at this level</p>}
                  {r.description && <p className="mt-2 text-[12px] text-subtle">{r.description}</p>}
                </Card>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}

function Definitions() {
  const me = useMe();
  const qc = useQueryClient();
  const company = hasPermission(me, "kpi.edit", "all");
  const depts = useDepartments();
  const [dept, setDept] = useState("");
  const [kind, setKind] = useState("");
  const [editing, setEditing] = useState<KpiDefinition | "new" | null>(null);
  const [deleting, setDeleting] = useState<KpiDefinition | null>(null);
  const q = useQuery({ queryKey: ["kpi-definitions", dept, kind], queryFn: () => api.get<KpiDefinition[]>("/kpi/definitions", { department: dept || undefined, kind: kind || undefined }) });
  const defaults = useMutation({ mutationFn: () => api.post<{ created: number }>("/kpi/definitions/load-defaults"), onSuccess: (r) => { toast.success(r.created ? `${r.created} KPIs added` : "Already up to date"); qc.invalidateQueries({ queryKey: ["kpi-definitions"] }); } });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/kpi/definitions/${id}`), onSuccess: () => { toast.success("Deleted"); setDeleting(null); qc.invalidateQueries({ queryKey: ["kpi-definitions"] }); } });
  const rows = q.data ?? [];
  return (
    <div>
      <ViewBar className="mb-3">
        <FilterSelect label="Owner" value={dept} onChange={setDept}><option value="">All</option><option value="company">Company-wide</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</FilterSelect>
        <FilterSelect label="Kind" value={kind} onChange={setKind}><option value="">Any kind</option>{Object.entries(KPI_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</FilterSelect>
        <div className="ml-auto flex gap-1.5">
          {company && <Button size="sm" loading={defaults.isPending} onClick={() => defaults.mutate()}>Load standard KPIs</Button>}
          <Button size="sm" variant="primary" onClick={() => setEditing("new")}><PlusIcon /> New KPI</Button>
        </div>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load KPIs" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? <EmptyState icon={<GaugeIcon />} title="No KPIs" /> : (
        <Table hide={{ sm: [2, 3, 4] }}>
          <thead><tr><Th>KPI</Th><Th>Owner</Th><Th>Kind</Th><Th>Unit</Th><Th>Status</Th><Th /></tr></thead>
          <tbody>{rows.map((k) => (
            <Tr key={k.id} onClick={() => setEditing(k)}>
              <Td className="font-medium">{k.name}<div className="font-mono text-[12px] font-normal text-subtle">{k.key}{k.kind === "FORMULA" && ` = ${k.formula}`}</div></Td>
              <Td className="text-muted">{k.business_unit_name ?? k.department_name ?? "Company"}</Td>
              <Td className="text-muted">{k.kind === "METRIC" ? `${AGGREGATION[k.aggregation] ?? k.aggregation} of ${k.source}` : KPI_KIND[k.kind]}</Td>
              <Td className="text-muted">{KPI_UNIT[k.unit]}</Td>
              <Td>{!k.is_active ? <Badge>Off</Badge> : !k.on_scorecard ? <Badge tone="slate">Building block</Badge> : <Badge tone="green">On scorecard</Badge>}{k.is_system && <Badge tone="blue" className="ml-1">Standard</Badge>}</Td>
              <Td align="right">{!k.is_system && <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setDeleting(k); }}>Delete</Button>}</Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <DefinitionDialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)} kpi={editing === "new" ? null : editing} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name ?? "KPI"}?`} danger confirmLabel="Delete" loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}

function DefinitionDialog({ open, onOpenChange, kpi }: { open: boolean; onOpenChange: (o: boolean) => void; kpi: KpiDefinition | null }) {
  const me = useMe();
  const qc = useQueryClient();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const sources = useQuery({ queryKey: ["kpi-sources"], queryFn: () => api.get<KpiSource[]>("/kpi/definitions/sources"), enabled: open, staleTime: Infinity });
  const init = () => ({
    name: kpi?.name ?? "", key: kpi?.key ?? "", description: kpi?.description ?? "", department_id: String(kpi?.department_id ?? (hasPermission(me, "kpi.edit", "all") ? "" : me.department?.id ?? "")),
    business_unit_id: String(kpi?.business_unit_id ?? ""), kind: (kpi?.kind ?? "METRIC") as KpiKind, source: kpi?.source ?? "", aggregation: kpi?.aggregation ?? "count",
    field: kpi?.field ?? "", date_field: kpi?.date_field ?? "", filters: kpi ? JSON.stringify(kpi.filters ?? {}, null, 0) : "{}", flags: kpi?.flags ?? [],
    formula: kpi?.formula ?? "", unit: (kpi?.unit ?? "COUNT") as KpiUnit, higher_is_better: kpi?.higher_is_better ?? true, position: String(kpi?.position ?? 0),
    on_scorecard: kpi?.on_scorecard ?? true, is_active: kpi?.is_active ?? true,
  });
  const [f, setF] = useState(init);
  const [errors, setErrors] = useState<Errors>({});
  const [preview, setPreview] = useState<string | null>(null);
  useOnChange(open ? kpi?.id ?? "new" : null, () => { setF(init()); setErrors({}); setPreview(null); });
  const s = (k: keyof ReturnType<typeof init>) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }));
  const src = (sources.data ?? []).find((x) => x.key === f.source);
  const body = () => {
    let filters: unknown = {};
    try { filters = JSON.parse(f.filters || "{}"); } catch { throw new Error("Filters must be JSON, e.g. {\"status\": [\"WON\"]}"); }
    return {
      name: f.name, key: f.key, description: f.description, department_id: f.department_id ? Number(f.department_id) : null, business_unit_id: f.business_unit_id ? Number(f.business_unit_id) : null,
      kind: f.kind, source: f.kind === "METRIC" ? f.source : "", aggregation: f.aggregation, field: f.field, date_field: f.date_field, filters, flags: f.flags, formula: f.kind === "FORMULA" ? f.formula : "",
      unit: f.unit, higher_is_better: f.higher_is_better, position: Number(f.position) || 0, on_scorecard: f.on_scorecard, is_active: f.is_active,
    };
  };
  const save = useMutation({
    mutationFn: () => (kpi ? api.patch(`/kpi/definitions/${kpi.id}`, body()) : api.post("/kpi/definitions", body())),
    meta: { form: true },
    onSuccess: () => { toast.success("KPI saved"); qc.invalidateQueries({ queryKey: ["kpi-definitions"] }); qc.invalidateQueries({ queryKey: ["kpi-scorecard"] }); onOpenChange(false); },
    onError: (e) => setErrors(e instanceof Error && !("status" in e) ? { filters: e.message } : errorsOf(e)),
  });
  const run = useMutation({
    mutationFn: () => api.post<{ value: string | null; from: string; to: string }>(`/kpi/definitions/preview?level=${hasPermission(me, "kpi.view", "all") ? "company" : "user"}`, body()),
    meta: { form: true },
    onSuccess: (r) => { setErrors({}); setPreview(`${kpiValue(r.value, f.unit)} (${fmtDate(r.from, "d MMM")} – ${fmtDate(r.to, "d MMM")})`); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const system = !!kpi?.is_system;
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={kpi ? `Edit ${kpi.name}` : "New KPI"} size="lg"
      footer={<>{f.kind !== "MANUAL" && <Button variant="ghost" className="mr-auto" loading={run.isPending} onClick={() => run.mutate()}>Preview this month</Button>}<Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Name" required error={errors.name}><Input value={f.name} onChange={s("name")} /></Field>
        <Field label="Key" required error={errors.key} hint="Used in formulas"><Input value={f.key} disabled={system} onChange={(e) => setF((x) => ({ ...x, key: e.target.value.toLowerCase().replace(/[^a-z0-9_]/g, "_") }))} className="font-mono" /></Field>
        <Field label="Description" error={errors.description} className="sm:col-span-2"><Input value={f.description} onChange={s("description")} /></Field>
        <Field label="Department" error={errors.department_id}><Select value={f.department_id} disabled={system} onChange={(e) => setF((x) => ({ ...x, department_id: e.target.value, business_unit_id: "" }))}><option value="">Company-wide</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Unit (division)" error={errors.business_unit_id}><Select value={f.business_unit_id} disabled={system || !f.department_id} onChange={s("business_unit_id")}><option value="">Whole department</option>{(units.data ?? []).filter((u) => String(u.department_id) === f.department_id).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></Field>
        <Field label="Kind" error={errors.kind}><Select value={f.kind} disabled={system} onChange={s("kind")}>{Object.entries(KPI_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Shown as" error={errors.unit}><Select value={f.unit} onChange={s("unit")}>{Object.entries(KPI_UNIT).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        {f.kind === "METRIC" && <>
          <Field label="Records" required error={errors.source}><Select value={f.source} disabled={system} onChange={(e) => setF((x) => ({ ...x, source: e.target.value, field: "", date_field: "", flags: [] }))}><option value="">Choose…</option>{(sources.data ?? []).map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</Select></Field>
          <Field label="Measure" error={errors.aggregation}><Select value={f.aggregation} disabled={system} onChange={(e) => setF((x) => ({ ...x, aggregation: e.target.value, field: "" }))}>{Object.entries(AGGREGATION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
          {f.aggregation !== "count" && <Field label={f.aggregation === "distinct" ? "Distinct by" : "Of"} error={errors.field}><Select value={f.field} disabled={system} onChange={s("field")}><option value="">Choose…</option>{((f.aggregation === "distinct" ? src?.distinct : src?.numbers) ?? []).map((o) => <option key={o.field} value={o.field}>{o.label}</option>)}</Select></Field>}
          <Field label="Counted by date" error={errors.date_field} hint="None: a snapshot of what's open now"><Select value={f.date_field} disabled={system} onChange={s("date_field")}><option value="">None (snapshot)</option>{(src?.dates ?? []).map((o) => <option key={o.field} value={o.field}>{o.label}</option>)}</Select></Field>
          <Field label="Filters" error={errors.filters} className="sm:col-span-2" hint={src?.filters.length ? `Fields: ${src.filters.map((x) => x.field).join(", ")}` : undefined}><Textarea rows={2} className="font-mono text-[13px]" disabled={system} value={f.filters} onChange={s("filters")} /></Field>
          {(src?.flags ?? []).length > 0 && (
            <Field label="Only records that are" error={errors.flags} className="sm:col-span-2">
              <div className="flex flex-wrap gap-x-4 gap-y-1.5">{src!.flags.map((fl) => (
                <label key={fl.key} className="flex items-center gap-2 text-[14px]"><Checkbox disabled={system} checked={f.flags.includes(fl.key)} onChange={(e) => setF((x) => ({ ...x, flags: e.target.checked ? [...x.flags, fl.key] : x.flags.filter((k) => k !== fl.key) }))} />{fl.label}</label>
              ))}</div>
            </Field>
          )}
        </>}
        {f.kind === "FORMULA" && <Field label="Formula" required error={errors.formula} className="sm:col-span-2" hint="Other KPI keys with + − × ÷ and brackets, e.g. leads_converted / leads_qualified * 100"><Input className="font-mono" disabled={system} value={f.formula} onChange={s("formula")} /></Field>}
        {f.kind === "MANUAL" && <p className="text-[13px] text-muted sm:col-span-2">Values are entered each month or quarter under Manual values.</p>}
        <Field label="Order" error={errors.position}><Input type="number" min={0} value={f.position} onChange={s("position")} /></Field>
        <div className="flex flex-col justify-end gap-1.5">
          <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.higher_is_better} onChange={(e) => setF((x) => ({ ...x, higher_is_better: e.target.checked }))} /> Higher is better</label>
          <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.on_scorecard} onChange={(e) => setF((x) => ({ ...x, on_scorecard: e.target.checked }))} /> Show on scorecards</label>
          <label className="flex items-center gap-2 text-[14px]"><Checkbox checked={f.is_active} onChange={(e) => setF((x) => ({ ...x, is_active: e.target.checked }))} /> Active</label>
        </div>
      </div>
      {preview && <p className="mt-4 rounded-lg bg-hover px-3 py-2 text-[14px]">This month: <span className="font-semibold">{preview}</span></p>}
      {(errors.detail || errors.non_field_errors) && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail || errors.non_field_errors}</p>}
    </Dialog>
  );
}

function Entries() {
  const qc = useQueryClient();
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<KpiEntry | null>(null);
  const q = useQuery({ queryKey: ["kpi-entries"], queryFn: () => api.get<Paginated<KpiEntry>>("/kpi/entries", { page_size: 200 }) });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/kpi/entries/${id}`), onSuccess: () => { toast.success("Deleted"); setDeleting(null); qc.invalidateQueries({ queryKey: ["kpi-entries"] }); } });
  const rows = q.data?.results ?? [];
  const where = (e: KpiEntry) => (e.user ? "Person" : e.team ? "Team" : e.business_unit ? "Unit" : e.department ? "Department" : "Company");
  return (
    <div>
      <div className="mb-3 flex justify-end"><Button size="sm" variant="primary" onClick={() => setAdding(true)}><PlusIcon /> Enter a value</Button></div>
      {q.isError ? <EmptyState title="Couldn't load values" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-40" /> : rows.length === 0 ? <EmptyState title="No manual values yet" description="Manual KPIs (e.g. client satisfaction) are entered here each period." /> : (
        <Table hide={{ sm: [3, 5] }}>
          <thead><tr><Th>KPI</Th><Th>Period</Th><Th>Level</Th><Th align="right">Value</Th><Th>Note</Th><Th /></tr></thead>
          <tbody>{rows.map((e) => (
            <Tr key={e.id}>
              <Td className="font-medium">{e.kpi_name}</Td><Td className="text-muted">{e.period === "QUARTER" ? "Quarter from " : ""}{fmtDate(e.period_start, "MMM yyyy")}</Td>
              <Td className="text-muted">{where(e)}</Td><Td align="right" className="tabular">{Number(e.value).toLocaleString("en-IN")}</Td>
              <Td className="max-w-[240px] truncate text-muted">{e.note}</Td>
              <Td align="right"><Button size="sm" variant="ghost" onClick={() => setDeleting(e)}>Delete</Button></Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <EntryDialog open={adding} onOpenChange={setAdding} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title="Delete this value?" danger confirmLabel="Delete" loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}

function EntryDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const me = useMe();
  const qc = useQueryClient();
  const kpis = useQuery({ queryKey: ["kpi-definitions", "", "MANUAL"], queryFn: () => api.get<KpiDefinition[]>("/kpi/definitions", { kind: "MANUAL" }), enabled: open });
  const [level, setLevel] = useState<Level>("department");
  const [id, setId] = useState("");
  const [f, setF] = useState({ kpi_id: "", period: "MONTH" as "MONTH" | "QUARTER", period_start: periodStarts("MONTH")[1], value: "", note: "" });
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open, () => { if (open) { setErrors({}); setLevel("department"); setId(String(me.department?.id ?? "")); setF({ kpi_id: "", period: "MONTH", period_start: periodStarts("MONTH")[1], value: "", note: "" }); } });
  const save = useMutation({
    mutationFn: () => {
      const who: Record<string, number | null> = { department: null, business_unit: null, team: null, user: null };
      if (level !== "company") who[level] = id ? Number(id) : level === "user" ? me.id : null;
      return api.post("/kpi/entries", { ...f, kpi_id: Number(f.kpi_id), ...who });
    },
    meta: { form: true },
    onSuccess: () => { toast.success("Value saved"); qc.invalidateQueries({ queryKey: ["kpi-entries"] }); qc.invalidateQueries({ queryKey: ["kpi-scorecard"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Enter a KPI value"
      footer={<><Button variant="secondary" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="KPI" required error={errors.kpi_id} className="sm:col-span-2"><Select value={f.kpi_id} onChange={(e) => setF((x) => ({ ...x, kpi_id: e.target.value }))}><option value="">Choose…</option>{(kpis.data ?? []).filter((k) => k.is_active).map((k) => <option key={k.id} value={k.id}>{k.name}</option>)}</Select></Field>
        <div className="flex flex-wrap gap-1.5 sm:col-span-2"><ScopePicker level={level} id={id} onLevel={setLevel} onId={setId} /></div>
        <Field label="Period" error={errors.period}><Select value={f.period} onChange={(e) => { const p = e.target.value as "MONTH" | "QUARTER"; setF((x) => ({ ...x, period: p, period_start: periodStarts(p)[0] })); }}><option value="MONTH">Month</option><option value="QUARTER">Quarter</option></Select></Field>
        <Field label="Starting" error={errors.period_start}><Select value={f.period_start} onChange={(e) => setF((x) => ({ ...x, period_start: e.target.value }))}>{periodStarts(f.period).map((s) => <option key={s} value={s}>{fmtDate(s, "MMMM yyyy")}</option>)}</Select></Field>
        <Field label="Value" required error={errors.value}><Input type="number" value={f.value} onChange={(e) => setF((x) => ({ ...x, value: e.target.value }))} /></Field>
        <Field label="Note" error={errors.note}><Input value={f.note} onChange={(e) => setF((x) => ({ ...x, note: e.target.value }))} /></Field>
      </div>
      {(errors.detail || errors.non_field_errors) && <p className="mt-2 text-[13px] text-danger-fg">{errors.detail || errors.non_field_errors}</p>}
    </Dialog>
  );
}
