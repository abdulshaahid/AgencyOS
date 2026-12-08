"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MegaphoneIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError, errorMessage } from "@/lib/api";
import { CAMPAIGN_CHANNEL, type Campaign } from "@/lib/crm";
import { fmtShortDate } from "@/lib/format";
import { useBusinessUnits, useDepartments, useOnChange } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Tone } from "@/lib/meta";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState, FilterSelect, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { Money } from "@/features/crm/bits";
import { useDebounced } from "@/lib/hooks";

export const CAMPAIGN_STATUS: Record<string, { label: string; tone: Tone }> = {
  PLANNED: { label: "Planned", tone: "neutral" }, ACTIVE: { label: "Active", tone: "green" }, PAUSED: { label: "Paused", tone: "amber" }, COMPLETED: { label: "Completed", tone: "slate" },
};

export function Campaigns() {
  const me = useMe();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [channel, setChannel] = useState("");
  const [editing, setEditing] = useState<Campaign | "new" | null>(null);
  const search = useDebounced(q);
  const list = useQuery({
    queryKey: ["campaigns", search, status, channel],
    queryFn: () => api.get<Paginated<Campaign>>("/marketing/campaigns", { q: search || undefined, status: status || undefined, channel: channel || undefined, page_size: 100 }),
    placeholderData: (p) => p,
  });
  const rows = list.data?.results ?? [];
  return (
    <div>
      <ViewBar className="mb-3">
        <SearchInput value={q} onChange={setQ} placeholder="Search campaigns" />
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="">Any status</option>{Object.entries(CAMPAIGN_STATUS).map(([v, s]) => <option key={v} value={v}>{s.label}</option>)}</FilterSelect>
        <FilterSelect label="Channel" value={channel} onChange={setChannel}><option value="">Any channel</option>{Object.entries(CAMPAIGN_CHANNEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</FilterSelect>
        {hasPermission(me, "marketing.create") && <Button size="sm" variant="primary" className="ml-auto" onClick={() => setEditing("new")}><PlusIcon /> New campaign</Button>}
      </ViewBar>
      {!list.data ? <Skeleton className="h-80" /> : !rows.length ? (
        <EmptyState icon={<MegaphoneIcon />} title="No campaigns" description="Campaigns tie leads to the spend that brought them in, so you can see cost per lead and acquisition cost." />
      ) : (
        <Table hide={{ sm: [1, 2, 4, 6, 7], lg: [7] }}>
          <thead><tr><Th>Campaign</Th><Th>Channel</Th><Th>Dates</Th><Th align="right">Leads</Th><Th align="right">Won</Th><Th align="right">Spend</Th><Th align="right">Cost / lead</Th><Th align="right">CAC</Th></tr></thead>
          <tbody>
            {rows.map((c) => (
              <Tr key={c.id} onClick={c.can_edit ? () => setEditing(c) : undefined}>
                <Td>
                  <span className="flex items-center gap-2"><span className="truncate font-medium">{c.name}</span><Badge tone={CAMPAIGN_STATUS[c.status]?.tone ?? "neutral"}>{CAMPAIGN_STATUS[c.status]?.label ?? c.status}</Badge></span>
                  <span className="block text-[12px] text-muted">{[c.code, c.business_unit?.name ?? c.department?.name].filter(Boolean).join(" · ")}</span>
                </Td>
                <Td className="text-muted">{CAMPAIGN_CHANNEL[c.channel] ?? c.channel}</Td>
                <Td className="whitespace-nowrap text-muted">{c.start_date ? fmtShortDate(c.start_date) : "—"}{c.end_date && ` – ${fmtShortDate(c.end_date)}`}</Td>
                <Td align="right" className="tabular">{c.stats?.leads ?? 0}</Td>
                <Td align="right" className="tabular">{c.stats?.won ?? 0}{c.stats?.conversion_rate != null && <span className="ml-1 text-[12px] text-muted">{c.stats.conversion_rate}%</span>}</Td>
                <Td align="right"><Money value={c.spend} /></Td>
                <Td align="right">{c.stats?.cost_per_lead ? <Money value={c.stats.cost_per_lead} /> : <span className="text-subtle">—</span>}</Td>
                <Td align="right">{c.stats?.cac ? <Money value={c.stats.cac} /> : <span className="text-subtle">—</span>}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <CampaignDialog campaign={editing === "new" ? undefined : editing ?? undefined} open={!!editing} onOpenChange={(o) => !o && setEditing(null)} />
    </div>
  );
}

const blank = { name: "", code: "", channel: "GOOGLE_ADS", status: "PLANNED", department_id: "", business_unit_id: "", target_department_ids: [] as number[], start_date: "", end_date: "", budget: "", spend: "", utm_source: "", utm_medium: "", description: "" };

function CampaignDialog({ campaign, open, onOpenChange }: { campaign?: Campaign; open: boolean; onOpenChange: (o: boolean) => void }) {
  const me = useMe();
  const qc = useQueryClient();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useOnChange(open ? `c-${campaign?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(campaign ? {
      name: campaign.name, code: campaign.code, channel: campaign.channel, status: campaign.status, department_id: String(campaign.department?.id ?? ""),
      business_unit_id: String(campaign.business_unit?.id ?? ""), target_department_ids: campaign.target_department_ids, start_date: campaign.start_date ?? "",
      end_date: campaign.end_date ?? "", budget: campaign.budget, spend: campaign.spend, utm_source: campaign.utm_source, utm_medium: campaign.utm_medium, description: campaign.description,
    } : { ...blank, department_id: String(me.department?.id ?? "") });
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, department_id: f.department_id ? Number(f.department_id) : null, business_unit_id: f.business_unit_id ? Number(f.business_unit_id) : null,
        start_date: f.start_date || null, end_date: f.end_date || null, budget: f.budget || "0", spend: f.spend || "0" };
      return campaign ? api.patch(`/marketing/campaigns/${campaign.id}`, { ...body, version: campaign.version }) : api.post("/marketing/campaigns", body);
    },
    onSuccess: () => { toast.success("Saved"); qc.invalidateQueries({ queryKey: ["campaigns"] }); onOpenChange(false); },
    onError: (e) => {
      if (e instanceof ApiError && e.body && typeof e.body === "object" && !Array.isArray(e.body)) setErrors(Object.fromEntries(Object.entries(e.body as Record<string, unknown>).map(([k, v]) => [k, Array.isArray(v) ? v.join(" ") : String(v)])));
      toast.error(errorMessage(e));
    },
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const toggleTarget = (id: number) => setF((s) => ({ ...s, target_department_ids: s.target_department_ids.includes(id) ? s.target_department_ids.filter((x) => x !== id) : [...s.target_department_ids, id] }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={campaign ? campaign.name : "New campaign"} size="lg"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="camp-form" loading={save.isPending}>Save</Button></>}>
      <form id="camp-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Name" required error={errors.name}><Input autoFocus value={f.name} onChange={set("name")} /></Field>
        <Field label="Code" error={errors.code} hint="Short reference, e.g. FAA-MAY-META"><Input value={f.code} onChange={set("code")} /></Field>
        <Field label="Channel"><Select value={f.channel} onChange={set("channel")}>{Object.entries(CAMPAIGN_CHANNEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</Select></Field>
        <Field label="Status"><Select value={f.status} onChange={set("status")}>{Object.entries(CAMPAIGN_STATUS).map(([v, s]) => <option key={v} value={v}>{s.label}</option>)}</Select></Field>
        <Field label="Run by" error={errors.department_id}>
          <Select value={f.department_id} onChange={(e) => setF((s) => ({ ...s, department_id: e.target.value, business_unit_id: "" }))}>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</Select>
        </Field>
        <Field label="Unit" error={errors.business_unit_id}>
          <Select value={f.business_unit_id} onChange={set("business_unit_id")}><option value="">Whole department</option>{(units.data ?? []).filter((u) => String(u.department_id) === f.department_id).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</Select>
        </Field>
        <Field label="Starts"><Input type="date" value={f.start_date} onChange={set("start_date")} /></Field>
        <Field label="Ends" error={errors.end_date}><Input type="date" value={f.end_date} onChange={set("end_date")} /></Field>
        <Field label="Budget (₹)"><Input type="number" min="0" value={f.budget} onChange={set("budget")} /></Field>
        <Field label="Spent so far (₹)"><Input type="number" min="0" value={f.spend} onChange={set("spend")} /></Field>
        <Field label="UTM source" hint="Leads with this utm_source are linked automatically"><Input value={f.utm_source} onChange={set("utm_source")} /></Field>
        <Field label="UTM medium"><Input value={f.utm_medium} onChange={set("utm_medium")} /></Field>
        <div className="sm:col-span-2">
          <p className="mb-1 text-[12px] text-muted">Generates leads for</p>
          <div className="flex flex-wrap gap-1.5">
            {(depts.data ?? []).map((d) => (
              <button key={d.id} type="button" onClick={() => toggleTarget(d.id)} aria-pressed={f.target_department_ids.includes(d.id)}
                className="rounded-md px-2 py-0.5 text-[13px] shadow-[inset_0_0_0_1px_var(--border)] aria-pressed:bg-[var(--c-blue-bg)] aria-pressed:text-[var(--c-blue)] aria-pressed:shadow-none">{d.name}</button>
            ))}
          </div>
        </div>
        <Field label="Notes" className="sm:col-span-2"><Textarea rows={2} value={f.description} onChange={set("description")} /></Field>
      </form>
    </Dialog>
  );
}
