"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowCounterClockwiseIcon, CheckCircleIcon, DownloadSimpleIcon, FileArrowUpIcon, UploadSimpleIcon, WarningIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError, downloadUrl, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import type { ImportJob } from "@/lib/crm";
import { useCrmMeta } from "@/lib/crm";
import { fmtRelative } from "@/lib/format";
import { useBusinessUnits, useDepartments, useOnChange, usePeoplePicker } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import type { Tone } from "@/lib/meta";
import { Button } from "@/components/ui/button";
import { Callout, Progress, StatCard } from "@/components/ui/card";
import { Checkbox, Field, Select } from "@/components/ui/input";
import { ConfirmDialog, PageHeader, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

interface Preview {
  total: number; valid: number; invalid: number; duplicates: number;
  rows: { row: number; name: string | null; phone: string; email: string; errors: string[]; duplicate: { visible: { code: string; name: string }[]; hidden_count: number; in_file?: boolean } | null }[];
}

const STATUS: Record<ImportJob["status"], { label: string; tone: Tone }> = {
  UPLOADED: { label: "Not run", tone: "neutral" }, RUNNING: { label: "Importing", tone: "blue" },
  COMPLETED: { label: "Completed", tone: "green" }, FAILED: { label: "Failed", tone: "red" }, ROLLED_BACK: { label: "Rolled back", tone: "slate" },
};
const STEPS = ["Upload", "Match columns", "Check", "Import"];

export default function ImportPage() {
  return <RequireCapability cap="import_leads"><Wizard /></RequireCapability>;
}

function Wizard() {
  const [jobId, setJobId] = useState<number | null>(null);
  const job = useQuery({
    queryKey: ["lead-import", jobId],
    queryFn: () => api.get<ImportJob>(`/crm/imports/${jobId}`),
    enabled: !!jobId,
    refetchInterval: (q) => (q.state.data?.status === "RUNNING" ? 1500 : false),
  });
  const [step, setStep] = useState(0);
  const j = job.data;
  const current = !jobId ? 0 : j && j.status !== "UPLOADED" ? 3 : step;

  return (
    <div className="mx-auto max-w-[900px]">
      <Crumb label="Import" />
      <PageHeader icon={<FileArrowUpIcon />} title="Import leads" description="Bring in leads from a spreadsheet. We check every row for missing details and duplicates before anything is saved."
        actions={<a href={downloadUrl("/crm/imports/template")}><Button variant="ghost" size="sm"><DownloadSimpleIcon /> Template</Button></a>} />
      <ol className="mb-6 flex flex-wrap gap-x-5 gap-y-2 text-[14px]">
        {STEPS.map((s, i) => (
          <li key={s} className={cn("flex items-center gap-2", i === current ? "font-medium text-foreground" : i < current ? "text-muted" : "text-subtle")}>
            <span className={cn("flex size-5 items-center justify-center rounded-full text-[12px] tabular", i < current ? "bg-[var(--c-green-bg)] text-[var(--c-green)]" : i === current ? "bg-foreground text-background" : "bg-hover")}>{i < current ? "✓" : i + 1}</span>
            {s}
          </li>
        ))}
      </ol>
      {current === 0 && <UploadStep onUploaded={(id) => { setJobId(id); setStep(1); }} />}
      {jobId && !j && <Skeleton className="h-64" />}
      {j && current === 1 && <MapStep job={j} onNext={() => setStep(2)} />}
      {j && current === 2 && <CheckStep job={j} onBack={() => setStep(1)} />}
      {j && current === 3 && <ResultStep job={j} onAgain={() => { setJobId(null); setStep(0); }} />}
      {current === 0 && <History onOpen={(id) => { setJobId(id); setStep(1); }} />}
    </div>
  );
}

function UploadStep({ onUploaded }: { onUploaded: (id: number) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const upload = useMutation({
    mutationFn: (f: File) => api.upload<ImportJob>("/crm/imports", {}, f),
    onSuccess: (j) => { toast.success(`Read ${j.total_rows} row${j.total_rows === 1 ? "" : "s"}`); onUploaded(j.id); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const pick = (f?: File | null) => f && upload.mutate(f);
  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files[0]); }}
      className={cn("flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-12 text-center transition-colors duration-150", drag ? "border-[var(--c-blue)] bg-[var(--c-blue-bg)]" : "border-border")}>
      <UploadSimpleIcon className="size-8 text-muted" />
      <div>
        <p className="text-[15px] font-medium">Drop a CSV or Excel file here</p>
        <p className="text-[13px] text-muted">Up to 10 MB. The first row should hold the column names.</p>
      </div>
      <input ref={input} type="file" accept=".csv,.xlsx,.xlsm" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
      <Button variant="primary" size="sm" disabled={upload.isPending} onClick={() => input.current?.click()}>{upload.isPending ? "Reading…" : "Choose file"}</Button>
    </div>
  );
}

function MapStep({ job, onNext }: { job: ImportJob; onNext: () => void }) {
  const qc = useQueryClient();
  const me = useMe();
  const meta = useCrmMeta();
  const depts = useDepartments();
  const units = useBusinessUnits();
  const people = usePeoplePicker("leads.edit");
  const [mapping, setMapping] = useState<Record<string, string>>(job.mapping);
  const [opts, setOpts] = useState(job.options);
  const [err, setErr] = useState<string | null>(null);
  useOnChange(job.id, () => { setMapping(job.mapping); setOpts(job.options); });
  const central = hasPermission(me, "leads.transfer", "all") || !!me.permissions["marketing.view"];
  const deptOptions = (depts.data ?? []).filter((d) => central || d.id === me.department?.id);
  const deptUnits = (units.data ?? []).filter((u) => u.department_id === opts.department_id);
  const used = new Set(Object.values(mapping).filter(Boolean));

  const save = useMutation({
    mutationFn: () => api.patch<ImportJob>(`/crm/imports/${job.id}`, { mapping, options: opts }),
    onSuccess: (j) => { qc.setQueryData(["lead-import", job.id], j); setErr(null); onNext(); },
    onError: (e) => setErr(e instanceof ApiError && e.body && typeof e.body === "object" ? Object.values(e.body as Record<string, unknown>).flat().join(" ") : errorMessage(e)),
  });

  return (
    <div className="flex flex-col gap-6">
      <section>
        <h2 className="mb-1 text-[16px] font-semibold">Match your columns</h2>
        <p className="mb-3 text-[14px] text-muted"><span className="font-medium text-foreground">{job.original_name}</span> · {job.total_rows} rows. We matched what we could; check the rest.</p>
        <Table>
          <thead><tr><Th>Lead field</Th><Th>Column in your file</Th><Th>First value</Th></tr></thead>
          <tbody>
            {job.fields_catalogue.map((f) => {
              const col = mapping[f.key] ?? "";
              return (
                <Tr key={f.key}>
                  <Td className="whitespace-nowrap">{f.label}{f.required && <span className="ml-0.5 text-danger-fg">*</span>}</Td>
                  <Td>
                    <Select value={col} onChange={(e) => setMapping({ ...mapping, [f.key]: e.target.value })} className="w-full min-w-40">
                      <option value="">Don&apos;t import</option>
                      {job.headers.map((h) => <option key={h} value={h} disabled={used.has(h) && h !== col}>{h}</option>)}
                    </Select>
                  </Td>
                  <Td className="max-w-56 truncate text-muted">{col ? job.sample[0]?.[col] || "—" : ""}</Td>
                </Tr>
              );
            })}
          </tbody>
        </Table>
        <p className="mt-2 text-[12px] text-subtle">Name and a phone or email are required. Source, priority and tags are matched by name; anything we don&apos;t recognise is left blank.</p>
      </section>

      <section className="grid gap-4 sm:grid-cols-2">
        <h2 className="text-[16px] font-semibold sm:col-span-2">Where the leads go</h2>
        <Field label="Department" required>
          <Select value={opts.department_id ?? ""} onChange={(e) => setOpts({ ...opts, department_id: e.target.value ? Number(e.target.value) : null, business_unit_id: null })}>
            <option value="">Choose…</option>
            {deptOptions.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
        </Field>
        <Field label="Business unit">
          <Select value={opts.business_unit_id ?? ""} onChange={(e) => setOpts({ ...opts, business_unit_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Whole department</option>
            {deptUnits.map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
          </Select>
        </Field>
        <Field label="If a lead already exists">
          <Select value={opts.duplicates ?? "SKIP"} onChange={(e) => setOpts({ ...opts, duplicates: e.target.value })}>
            <option value="SKIP">Skip it</option>
            <option value="UPDATE">Fill in the existing lead&apos;s blanks</option>
            <option value="CREATE">Import it anyway</option>
          </Select>
        </Field>
        {meta.data?.can.assign && (
          <Field label="Owner" hint={opts.distribute ? "Distribution rules pick the owner." : "Leave empty to keep them unassigned."}>
            <Select value={opts.owner_id ?? ""} disabled={!!opts.distribute} onChange={(e) => setOpts({ ...opts, owner_id: e.target.value ? Number(e.target.value) : null })}>
              <option value="">Unassigned</option>
              {(people.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </Select>
          </Field>
        )}
        {meta.data?.can.assign && (
          <label className="flex items-center gap-2 text-[14px] sm:col-span-2">
            <Checkbox checked={!!opts.distribute} onChange={(e) => setOpts({ ...opts, distribute: e.target.checked, owner_id: e.target.checked ? null : opts.owner_id })} />
            Share them out using the distribution rules
          </label>
        )}
      </section>

      {err && <Callout tone="red" icon={<WarningIcon />}>{err}</Callout>}
      <div className="flex justify-end"><Button variant="primary" disabled={save.isPending} onClick={() => save.mutate()}>{save.isPending ? "Saving…" : "Check rows"}</Button></div>
    </div>
  );
}

function CheckStep({ job, onBack }: { job: ImportJob; onBack: () => void }) {
  const qc = useQueryClient();
  const preview = useQuery({ queryKey: ["lead-import", job.id, "preview", job.mapping, job.options], queryFn: () => api.get<Preview>(`/crm/imports/${job.id}/preview`) });
  const run = useMutation({
    mutationFn: () => api.post<ImportJob>(`/crm/imports/${job.id}/run`),
    onSuccess: (j) => { qc.setQueryData(["lead-import", job.id], { ...j, status: "RUNNING" }); qc.invalidateQueries({ queryKey: ["lead-import", job.id] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const p = preview.data;
  if (preview.isError) return <Callout tone="red" icon={<WarningIcon />}>{errorMessage(preview.error)} <button className="underline" onClick={onBack}>Back</button></Callout>;
  if (!p) return <Skeleton className="h-64" />;
  const policy = job.options.duplicates ?? "SKIP";
  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Rows" value={p.total} />
        <StatCard label="Ready" value={p.valid} tone="good" />
        <StatCard label="With problems" value={p.invalid} tone={p.invalid ? "danger" : "default"} />
        <StatCard label="Already exist" value={p.duplicates} tone={p.duplicates ? "warn" : "default"} hint={policy === "SKIP" ? "Will be skipped" : policy === "UPDATE" ? "Will update blanks" : "Will import anyway"} />
      </div>
      {p.invalid > 0 && <Callout tone="orange" icon={<WarningIcon />}>Rows with problems are left out. After the import you can download them as a CSV, fix them and import again.</Callout>}
      <Table hide={{ sm: [3, 4] }}>
        <thead><tr><Th>Row</Th><Th>Name</Th><Th>Phone</Th><Th>Email</Th><Th>Check</Th></tr></thead>
        <tbody>
          {p.rows.map((r) => (
            <Tr key={r.row}>
              <Td className="text-muted tabular">{r.row}</Td>
              <Td>{r.name || <span className="text-subtle">—</span>}</Td>
              <Td className="tabular">{r.phone}</Td>
              <Td className="max-w-48 truncate">{r.email}</Td>
              <Td>
                {r.errors.length ? <span className="text-danger-fg">{r.errors.join("; ")}</span>
                  : r.duplicate ? <span className="text-warning">{r.duplicate.in_file ? "Repeated in this file" : r.duplicate.visible.length ? `Matches ${r.duplicate.visible.map((d) => d.code).join(", ")}` : "Exists in another division"}</span>
                  : <span className="text-muted">Ready</span>}
              </Td>
            </Tr>
          ))}
        </tbody>
      </Table>
      {p.total > p.rows.length && <p className="text-[12px] text-subtle">Showing the first {p.rows.length} of {p.total} rows.</p>}
      <div className="flex justify-between">
        <Button variant="ghost" onClick={onBack}>Back</Button>
        <Button variant="primary" disabled={!p.valid || run.isPending} onClick={() => run.mutate()}>Import {p.valid} lead{p.valid === 1 ? "" : "s"}</Button>
      </div>
    </div>
  );
}

function ResultStep({ job, onAgain }: { job: ImportJob; onAgain: () => void }) {
  const qc = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const rollback = useMutation({
    mutationFn: () => api.post<ImportJob & { removed: number }>(`/crm/imports/${job.id}/rollback`),
    onSuccess: (j) => { qc.setQueryData(["lead-import", job.id], j); qc.invalidateQueries({ queryKey: ["leads"] }); toast.success(`Removed ${j.removed} lead${j.removed === 1 ? "" : "s"}`); setConfirm(false); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  useOnChange(job.status, () => { if (job.status === "COMPLETED") qc.invalidateQueries({ queryKey: ["leads"] }); });

  if (job.status === "RUNNING") {
    const pct = job.total_rows ? (job.processed_rows / job.total_rows) * 100 : 0;
    return (
      <div className="flex flex-col gap-3 rounded-xl bg-callout p-6">
        <p className="text-[15px] font-medium">Importing {job.original_name}…</p>
        <Progress value={pct} />
        <p className="text-[13px] text-muted tabular">{job.processed_rows} of {job.total_rows} rows</p>
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-5">
      {job.status === "COMPLETED" && <Callout tone="green" icon={<CheckCircleIcon />}>Import finished {job.finished_at && fmtRelative(job.finished_at)}.</Callout>}
      {job.status === "FAILED" && <Callout tone="red" icon={<WarningIcon />}>The import stopped with an error. Nothing after the failing row was saved.</Callout>}
      {job.status === "ROLLED_BACK" && <Callout icon={<ArrowCounterClockwiseIcon />}>This import was rolled back {job.rolled_back_at && fmtRelative(job.rolled_back_at)}. The leads it created were removed.</Callout>}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatCard label="Created" value={job.created_count} tone="good" />
        <StatCard label="Updated" value={job.updated_count} />
        <StatCard label="Skipped duplicates" value={job.duplicate_count} />
        <StatCard label="Errors" value={job.error_count} tone={job.error_count ? "danger" : "default"} />
      </div>
      <div className="flex flex-wrap gap-2">
        <Link href="/leads"><Button variant="primary" size="sm">Open leads</Button></Link>
        {job.error_count > 0 && <a href={downloadUrl(`/crm/imports/${job.id}/errors.csv`)}><Button variant="ghost" size="sm"><DownloadSimpleIcon /> Rows with errors</Button></a>}
        {job.status === "COMPLETED" && job.created_count > 0 && <Button variant="ghost" size="sm" onClick={() => setConfirm(true)}><ArrowCounterClockwiseIcon /> Roll back</Button>}
        <Button variant="ghost" size="sm" onClick={onAgain}>Import another file</Button>
      </div>
      <ConfirmDialog open={confirm} onOpenChange={setConfirm} danger title="Roll back this import?" confirmLabel="Remove leads" loading={rollback.isPending}
        description={`The ${job.created_count} leads this import created will be removed. Leads it updated keep their changes.`} onConfirm={() => rollback.mutate()} />
    </div>
  );
}

function History({ onOpen }: { onOpen: (id: number) => void }) {
  const list = useQuery({ queryKey: ["lead-imports"], queryFn: () => api.get<Paginated<ImportJob>>("/crm/imports", { page_size: 10 }) });
  const rows = list.data?.results ?? [];
  if (!rows.length) return null;
  return (
    <section className="mt-10">
      <h2 className="mb-2 text-[16px] font-semibold">Recent imports</h2>
      <Table hide={{ sm: [3, 4] }}>
        <thead><tr><Th>File</Th><Th>Status</Th><Th align="right">Created</Th><Th>By</Th><Th>When</Th></tr></thead>
        <tbody>
          {rows.map((j) => (
            <Tr key={j.id} onClick={() => onOpen(j.id)}>
              <Td className="max-w-64 truncate font-medium">{j.original_name}</Td>
              <Td><Badge tone={STATUS[j.status].tone}>{STATUS[j.status].label}</Badge></Td>
              <Td align="right" className="tabular">{j.created_count}</Td>
              <Td className="text-muted">{j.created_by?.full_name}</Td>
              <Td className="text-muted">{fmtRelative(j.created_at)}</Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </section>
  );
}
