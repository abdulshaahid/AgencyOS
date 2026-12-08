"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FlaskIcon, PlusIcon, ShuffleIcon, TrashIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError, errorMessage } from "@/lib/api";
import { METHOD, useCrmMeta, type Campaign, type DistributionRule } from "@/lib/crm";
import { useBusinessUnits, useDepartments, useOnChange, usePeoplePicker } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { AvatarStack } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Field, Input, Select, Switch } from "@/components/ui/input";
import { ConfirmDialog, EmptyState, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

/** Lead distribution rules: first matching active rule (by position) picks the owner. */
export function Distribution() {
  const me = useMe();
  const qc = useQueryClient();
  const meta = useCrmMeta();
  const list = useQuery({ queryKey: ["distribution-rules"], queryFn: () => api.get<DistributionRule[]>("/marketing/distribution-rules") });
  const [editing, setEditing] = useState<DistributionRule | "new" | null>(null);
  const [testing, setTesting] = useState(false);
  const toggle = useMutation({
    mutationFn: (r: DistributionRule) => api.patch(`/marketing/distribution-rules/${r.id}`, { is_active: !r.is_active, version: r.version }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["distribution-rules"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const sources = new Map((meta.data?.sources ?? []).map((s) => [s.id, s.name]));
  const describe = (c: Record<string, unknown>) => {
    const parts: string[] = [];
    if (Array.isArray(c.source_ids) && c.source_ids.length) parts.push(`source ${c.source_ids.map((i) => sources.get(i as number) ?? i).join(" or ")}`);
    if (Array.isArray(c.campaign_ids) && c.campaign_ids.length) parts.push(`${c.campaign_ids.length} campaign${c.campaign_ids.length === 1 ? "" : "s"}`);
    if (Array.isArray(c.cities) && c.cities.length) parts.push(`city ${c.cities.join(", ")}`);
    if (c.interest_contains) parts.push(`interest has “${c.interest_contains}”`);
    if (c.utm_source) parts.push(`utm_source ${c.utm_source}`);
    return parts.length ? parts.join(" · ") : "Any lead";
  };
  const rows = list.data ?? [];
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-[14px] text-muted">New leads go to the first active rule that matches, top to bottom.</p>
        <div className="flex gap-1.5">
          <Button size="sm" variant="ghost" onClick={() => setTesting(true)}><FlaskIcon /> Test</Button>
          {hasPermission(me, "marketing.create") && <Button size="sm" variant="primary" onClick={() => setEditing("new")}><PlusIcon /> New rule</Button>}
        </div>
      </div>
      {!list.data ? <Skeleton className="h-64" /> : !rows.length ? (
        <EmptyState icon={<ShuffleIcon />} title="No distribution rules" description="Without rules, new leads stay unassigned until someone picks them up." />
      ) : (
        <Table hide={{ sm: [0, 3, 5] }}>
          <thead><tr><Th>#</Th><Th>Rule</Th><Th>Routes to</Th><Th>Method</Th><Th>Members</Th><Th align="right">Assigned</Th><Th align="center">Active</Th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <Tr key={r.id} onClick={r.can_edit ? () => setEditing(r) : undefined}>
                <Td className="text-muted tabular">{r.position}</Td>
                <Td><span className="font-medium">{r.name}</span><span className="block text-[12px] text-muted">{describe(r.conditions)}</span></Td>
                <Td>{[r.department?.name, r.business_unit?.name].filter(Boolean).join(" › ")}</Td>
                <Td><Badge tone="neutral">{METHOD[r.method]}</Badge>{r.only_present && <span className="ml-1.5 text-[12px] text-muted">present only</span>}</Td>
                <Td><AvatarStack users={r.members} /></Td>
                <Td align="right" className="tabular">{r.assigned_count}{r.last_assigned && <span className="block text-[12px] text-muted">last: {r.last_assigned.full_name}</span>}</Td>
                <Td align="center"><span onClick={(e) => e.stopPropagation()} className="inline-flex"><Switch checked={r.is_active} disabled={!r.can_edit || toggle.isPending} onCheckedChange={() => toggle.mutate(r)} label={`${r.name} active`} /></span></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <RuleDialog rule={editing === "new" ? undefined : editing ?? undefined} open={!!editing} onOpenChange={(o) => !o && setEditing(null)} nextPosition={(rows.at(-1)?.position ?? 0) + 10} />
      <TestDialog open={testing} onOpenChange={setTesting} />
    </div>
  );
}

const blank = { name: "", position: 10, is_active: true, method: "ROUND_ROBIN", only_present: true, department_id: "", business_unit_id: "", member_ids: [] as number[], source_ids: [] as number[], campaign_ids: [] as number[], cities: "", interest_contains: "", utm_source: "" };

function RuleDialog({ rule, open, onOpenChange, nextPosition }: { rule?: DistributionRule; open: boolean; onOpenChange: (o: boolean) => void; nextPosition: number }) {
  const me = useMe();
  const qc = useQueryClient();
  const meta = useCrmMeta();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const people = usePeoplePicker("leads.edit");
  const campaigns = useQuery({ queryKey: ["campaigns", "picker"], queryFn: () => api.get<Paginated<Campaign>>("/marketing/campaigns", { status: "PLANNED,ACTIVE", page_size: 200 }), enabled: open });
  const [f, setF] = useState(blank);
  const [err, setErr] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  useOnChange(open ? `r-${rule?.id ?? "new"}` : null, () => {
    setErr(null);
    const c = (rule?.conditions ?? {}) as Record<string, unknown>;
    setF(rule ? {
      name: rule.name, position: rule.position, is_active: rule.is_active, method: rule.method, only_present: rule.only_present,
      department_id: String(rule.department?.id ?? ""), business_unit_id: String(rule.business_unit?.id ?? ""), member_ids: rule.members.map((m) => m.id),
      source_ids: (c.source_ids as number[]) ?? [], campaign_ids: (c.campaign_ids as number[]) ?? [], cities: ((c.cities as string[]) ?? []).join(", "),
      interest_contains: (c.interest_contains as string) ?? "", utm_source: (c.utm_source as string) ?? "",
    } : { ...blank, position: nextPosition, department_id: String(me.department?.id ?? "") });
  });
  const save = useMutation({
    mutationFn: () => {
      const conditions: Record<string, unknown> = {};
      if (f.source_ids.length) conditions.source_ids = f.source_ids;
      if (f.campaign_ids.length) conditions.campaign_ids = f.campaign_ids;
      const cities = f.cities.split(",").map((s) => s.trim()).filter(Boolean);
      if (cities.length) conditions.cities = cities;
      if (f.interest_contains.trim()) conditions.interest_contains = f.interest_contains.trim();
      if (f.utm_source.trim()) conditions.utm_source = f.utm_source.trim();
      const body = { name: f.name, position: Number(f.position), is_active: f.is_active, method: f.method, only_present: f.only_present, member_ids: f.member_ids, conditions,
        department_id: f.department_id ? Number(f.department_id) : null, business_unit_id: f.business_unit_id ? Number(f.business_unit_id) : null };
      return rule ? api.patch(`/marketing/distribution-rules/${rule.id}`, { ...body, version: rule.version }) : api.post("/marketing/distribution-rules", body);
    },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["distribution-rules"] }); onOpenChange(false); },
    onError: (e) => setErr(e instanceof ApiError && e.body && typeof e.body === "object" ? Object.values(e.body as Record<string, unknown>).flat().join(" ") : errorMessage(e)),
  });
  const del = useMutation({
    mutationFn: () => api.del(`/marketing/distribution-rules/${rule!.id}`),
    onSuccess: () => { toast.success("Deleted"); qc.invalidateQueries({ queryKey: ["distribution-rules"] }); setDeleting(false); onOpenChange(false); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const toggle = (k: "member_ids" | "source_ids" | "campaign_ids", id: number) => setF((s) => ({ ...s, [k]: s[k].includes(id) ? s[k].filter((x) => x !== id) : [...s[k], id] }));
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const chip = "rounded-md px-2 py-0.5 text-[13px] shadow-[inset_0_0_0_1px_var(--border)] aria-pressed:bg-[var(--c-blue-bg)] aria-pressed:text-[var(--c-blue)] aria-pressed:shadow-none";
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={rule ? rule.name : "New distribution rule"} size="lg"
      footer={<>
        {rule && <Button variant="ghost" className="mr-auto text-danger-fg" onClick={() => setDeleting(true)}><TrashIcon /> Delete</Button>}
        <Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="rule-form" loading={save.isPending}>Save</Button>
      </>}>
      <form id="rule-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Name" required><Input autoFocus value={f.name} onChange={set("name")} /></Field>
        <Field label="Order" hint="Lower runs first"><Input type="number" value={f.position} onChange={set("position")} /></Field>
        <Field label="Routes to department"><Select value={f.department_id} onChange={(e) => setF((s) => ({ ...s, department_id: e.target.value, business_unit_id: "" }))}>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Unit"><Select value={f.business_unit_id} onChange={set("business_unit_id")}><option value="">Whole department</option>{(units.data ?? []).filter((u) => String(u.department_id) === f.department_id).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select></Field>
        <Field label="How to pick"><Select value={f.method} onChange={set("method")}>{Object.entries(METHOD).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <label className="flex items-center gap-2 self-end pb-1.5 text-[14px]"><Checkbox checked={f.only_present} onChange={(e) => setF((s) => ({ ...s, only_present: e.target.checked }))} /> Skip people on leave or absent today</label>
        <div className="sm:col-span-2">
          <p className="mb-1 text-[12px] text-muted">Members</p>
          <div className="flex max-h-36 flex-wrap gap-1.5 overflow-y-auto">
            {(people.data ?? []).map((p) => <button key={p.id} type="button" aria-pressed={f.member_ids.includes(p.id)} onClick={() => toggle("member_ids", p.id)} className={chip}>{p.full_name}</button>)}
          </div>
        </div>
        <p className="pt-2 text-[12px] font-medium text-subtle sm:col-span-2">Only for leads that match (leave empty for any lead)</p>
        <div className="sm:col-span-2">
          <p className="mb-1 text-[12px] text-muted">Sources</p>
          <div className="flex flex-wrap gap-1.5">{(meta.data?.sources ?? []).map((s) => <button key={s.id} type="button" aria-pressed={f.source_ids.includes(s.id)} onClick={() => toggle("source_ids", s.id)} className={chip}>{s.name}</button>)}</div>
        </div>
        {(campaigns.data?.results.length ?? 0) > 0 && (
          <div className="sm:col-span-2">
            <p className="mb-1 text-[12px] text-muted">Campaigns</p>
            <div className="flex flex-wrap gap-1.5">{campaigns.data!.results.map((c) => <button key={c.id} type="button" aria-pressed={f.campaign_ids.includes(c.id)} onClick={() => toggle("campaign_ids", c.id)} className={chip}>{c.name}</button>)}</div>
          </div>
        )}
        <Field label="Cities" hint="Comma separated"><Input value={f.cities} onChange={set("cities")} placeholder="Kochi, Calicut" /></Field>
        <Field label="Interest contains"><Input value={f.interest_contains} onChange={set("interest_contains")} placeholder="digital marketing" /></Field>
        <Field label="UTM source"><Input value={f.utm_source} onChange={set("utm_source")} /></Field>
        {err && <Callout tone="red" className="sm:col-span-2">{err}</Callout>}
      </form>
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} danger title="Delete this rule?" confirmLabel="Delete" loading={del.isPending} onConfirm={() => del.mutate()} />
    </Dialog>
  );
}

function TestDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const meta = useCrmMeta();
  const depts = useDepartments();
  const [f, setF] = useState({ department_id: "", source_id: "", city: "", interest: "" });
  const [result, setResult] = useState<{ rule: { name: string } | null; user: { full_name: string } | null } | null>(null);
  const run = useMutation({
    mutationFn: () => api.post<typeof result>("/marketing/distribution-rules/test", { ...f, department_id: f.department_id || null, source_id: f.source_id || null }),
    onSuccess: setResult,
    onError: (e) => toast.error(errorMessage(e)),
  });
  useOnChange(open, () => setResult(null));
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Test distribution" description="See who would get a lead like this. Nothing is assigned and the rotation doesn't move."
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Close</Button><Button variant="primary" type="submit" form="test-form" loading={run.isPending}>Test</Button></>}>
      <form id="test-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); run.mutate(); }}>
        <Field label="Department"><Select value={f.department_id} onChange={set("department_id")}><option value="">—</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select></Field>
        <Field label="Source"><Select value={f.source_id} onChange={set("source_id")}><option value="">—</option>{(meta.data?.sources ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></Field>
        <Field label="City"><Input value={f.city} onChange={set("city")} /></Field>
        <Field label="Interested in"><Input value={f.interest} onChange={set("interest")} /></Field>
        {result && (
          <Callout tone={result.rule ? "green" : "gray"} className="sm:col-span-2">
            {result.rule ? <>Rule <b>{result.rule.name}</b> → {result.user ? <b>{result.user.full_name}</b> : "nobody available (lead stays unassigned)"}</> : "No rule matches; the lead would stay unassigned."}
          </Callout>
        )}
      </form>
    </Dialog>
  );
}
