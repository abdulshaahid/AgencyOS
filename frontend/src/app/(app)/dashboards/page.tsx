"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PresentationChartIcon, WarningIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, fmtRelative, formatINR } from "@/lib/format";
import { usePeoplePicker } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, Progress } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/input";
import { EmptyState, FilterSelect, PageHeader, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { PairBars } from "@/components/charts/pair-bars";

/* eslint-disable @typescript-eslint/no-explicit-any -- widget payloads are loose JSON from the dashboards API */
type W = Record<string, any>;
interface Board { board: "ceo" | "coo"; as_of: string; financial_year: { start: string; end: string }; widgets: Record<string, W> }

export default function DashboardsPage() {
  return <RequireCapability cap={["view_company_dashboard", "view_department_dashboard"]}><Suspense fallback={<Skeleton className="h-64" />}><Dashboards /></Suspense></RequireCapability>;
}

function Dashboards() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const tab = useSearchParams().get("b") ?? "ceo";
  const admin = hasPermission(me, "rbac.edit");
  const items = [{ value: "ceo", label: "Company (CEO)" }, { value: "coo", label: "Operations (COO)" }, ...(admin ? [{ value: "access", label: "Widget access" }] : [])];
  return (
    <div>
      <PageHeader icon={<PresentationChartIcon />} title="Company dashboard" description="Live figures across every department. Directors see the widgets granted to them.">
        <Tabs value={tab} onValueChange={(v) => router.replace(`${pathname}?b=${v}`)} items={items} />
      </PageHeader>
      {tab === "access" && admin ? <Access /> : <BoardView board={tab === "coo" ? "coo" : "ceo"} />}
    </div>
  );
}

function BoardView({ board }: { board: "ceo" | "coo" }) {
  const q = useQuery({ queryKey: ["dashboard", board], queryFn: () => api.get<Board>(`/dashboards/${board === "ceo" ? "company" : "operations"}`), refetchInterval: 5 * 60_000 });
  if (q.isError) return <EmptyState title="Not available" description={errorMessage(q.error)} />;
  if (!q.data) return <Skeleton className="h-96" />;
  const w = q.data.widgets;
  const order = Object.keys(w);
  return (
    <div>
      <p className="mb-4 text-[13px] text-subtle">Updated {fmtRelative(q.data.as_of)} · FY {fmtDate(q.data.financial_year.start, "MMM yyyy")} – {fmtDate(q.data.financial_year.end, "MMM yyyy")}</p>
      <div className="grid gap-4 xl:grid-cols-2">
        {order.map((k) => {
          const R = RENDER[k];
          const wide = WIDE.has(k);
          return (
            <Card key={k} className={wide ? "p-5 xl:col-span-2" : "p-5"}>
              <h2 className="mb-3 text-[15px] font-semibold">{w[k].label}</h2>
              {R ? <R w={w[k]} /> : <pre className="text-[12px]">{JSON.stringify(w[k], null, 1)}</pre>}
            </Card>
          );
        })}
      </div>
    </div>
  );
}

const WIDE = new Set(["revenue", "position", "projects", "department_activity", "productivity", "attendance"]);
const rs = (v: unknown) => formatINR(String(v ?? 0), { decimals: 0 });
const pct = (v: unknown) => (v === null || v === undefined ? "—" : `${v}%`);

function Stats({ children }: { children: React.ReactNode }) {
  return <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-4">{children}</div>;
}
function Mini({ label, value, hint, tone }: { label: string; value: React.ReactNode; hint?: React.ReactNode; tone?: "danger" | "good" }) {
  return (
    <div className="min-w-0 rounded-lg bg-hover px-3 py-2">
      <div className="truncate text-[12px] text-muted">{label}</div>
      <div className={`mt-0.5 text-[16px] font-semibold whitespace-nowrap tabular sm:text-[18px] ${tone === "danger" ? "text-danger-fg" : ""}`}>{value}</div>
      {hint && <div className="text-[11px] text-subtle">{hint}</div>}
    </div>
  );
}
function Rows({ cols, rows }: { cols: [string, string, ((r: W) => React.ReactNode)?, boolean?][]; rows: W[] }) {
  if (!rows?.length) return <p className="text-[13px] text-subtle">Nothing yet.</p>;
  return (
    <Table>
      <thead><tr>{cols.map(([h, , , right], i) => <Th key={h} align={right ?? i > 0 ? "right" : "left"}>{h}</Th>)}</tr></thead>
      <tbody>{rows.map((r, n) => <Tr key={r.id ?? n}>{cols.map(([h, k, fmt, right], i) => <Td key={h} align={right ?? i > 0 ? "right" : "left"} className={i === 0 ? "font-medium" : "tabular"}>{fmt ? fmt(r) : r[k]}</Td>)}</Tr>)}</tbody>
    </Table>
  );
}

const RENDER: Record<string, (p: { w: W }) => React.ReactNode> = {
  revenue: ({ w }) => (
    <>
      <Stats>
        <Mini label="Revenue this year" value={rs(w.year)} hint={`${rs(w.month)} this month`} />
        <Mini label="Expenses this year" value={rs(w.expenses_year)} hint={`${rs(w.expenses_month)} this month`} />
        <Mini label="Operating result" value={rs(w.result_year)} tone={Number(w.result_year) < 0 ? "danger" : undefined} hint={`${rs(w.result_month)} this month`} />
        <Mini label="Margin" value={Number(w.year) ? `${Math.round((Number(w.result_year) * 100) / Number(w.year))}%` : "—"} />
      </Stats>
      <PairBars labels={["Revenue", "Expenses"]} data={(w.series ?? []).map((s: W) => ({ label: fmtDate(s.month, "MMM"), a: Number(s.revenue), b: Number(s.expenses) }))} />
    </>
  ),
  department_revenue: ({ w }) => <Rows rows={w.rows} cols={[["Department", "name"], ["Revenue", "income", (r) => rs(r.income)], ["Expenses", "expenses", (r) => rs(r.expenses)], ["Result", "net", (r) => rs(r.net)]]} />,
  position: ({ w }) => (
    <>
      <Stats>
        <Mini label="Cash and bank" value={rs(w.cash_and_bank)} />
        <Mini label="Receivables" value={rs(w.receivables)} hint={`${rs(w.receivables_overdue)} overdue`} />
        <Mini label="Payables" value={rs(w.payables)} />
        <Mini label="Salary payable" value={rs(w.salary_payable)} />
      </Stats>
      <Rows rows={w.accounts} cols={[["Account", "name", (r) => <>{r.name}{r.account_last4 && <span className="text-subtle"> ••{r.account_last4}</span>}</>], ["Balance", "balance", (r) => rs(r.balance)]]} />
    </>
  ),
  leads: ({ w }) => (
    <>
      <Stats><Mini label="New enquiries this month" value={w.new} hint={`${w.raw_new} lead records`} /><Mini label="Converted this month" value={w.won} /></Stats>
      <Rows rows={w.by_department} cols={[["Department", "name"], ["New", "new"], ["Converted", "won"]]} />
      <p className="mt-2 text-[12px] text-subtle">{w.note}</p>
    </>
  ),
  targets: ({ w }) => !w.rows?.length ? <p className="text-[13px] text-subtle">No department targets for this month or quarter.</p> : (
    <ul className="space-y-3">{w.rows.map((r: W) => (
      <li key={r.id} className="text-[13px]">
        <div className="mb-1 flex justify-between gap-2"><span><span className="font-medium">{r.for}</span> · {r.measure}{r.period === "QUARTER" && " (quarter)"}</span><span className="tabular">{Number(r.actual).toLocaleString("en-IN")} / {Number(r.target).toLocaleString("en-IN")} · {pct(r.achievement)}</span></div>
        <Progress value={Math.min(r.achievement ?? 0, 100)} tone={r.achievement >= 100 ? "good" : "primary"} />
      </li>
    ))}</ul>
  ),
  productivity: ({ w }) => (
    <>
      <Stats><Mini label="Hours logged this month" value={w.hours} /><Mini label="Utilisation" value={pct(w.utilisation)} /><Mini label="Tasks completed" value={w.tasks_completed} /></Stats>
      <Rows rows={w.by_department} cols={[["Department", "name"], ["People", "people"], ["Hours", "hours"], ["Utilisation", "utilisation", (r) => pct(r.utilisation)], ["Tasks done", "tasks_completed"]]} />
    </>
  ),
  attendance: ({ w }) => (
    <>
      <Stats><Mini label="Present" value={`${w.present}/${w.people - w.on_leave}`} hint={pct(w.rate)} /><Mini label="Late" value={w.late} /><Mini label="On leave" value={w.on_leave} /><Mini label="Not in" value={w.not_in} tone={w.not_in ? "danger" : undefined} /></Stats>
      <Rows rows={w.by_department} cols={[["Department", "name"], ["People", "people"], ["Present", "present"], ["Late", "late"], ["On leave", "on_leave"], ["Not in", "not_in"], ["Rate", "rate", (r) => pct(r.rate)]]} />
    </>
  ),
  tasks: ({ w }) => (
    <>
      <Stats><Mini label="Open" value={w.open} /><Mini label="Due today" value={w.due_today} /><Mini label="Overdue" value={w.overdue} tone={w.overdue ? "danger" : undefined} /><Mini label="Done today" value={w.done_today} /></Stats>
      <Rows rows={w.by_department} cols={[["Department", "name"], ["Open", "open"], ["Due today", "due_today"], ["Overdue", "overdue"], ["Done today", "done_today"]]} />
    </>
  ),
  follow_ups: ({ w }) => (
    <>
      <Stats><Mini label="Overdue" value={w.overdue} tone={w.overdue ? "danger" : undefined} /><Mini label="Done in 7 days" value={w.done_7d} /></Stats>
      <Rows rows={w.by_department} cols={[["Department", "name"], ["Overdue", "overdue"], ["Done (7d)", "done_7d"]]} />
    </>
  ),
  department_activity: ({ w }) => <Rows rows={w.rows} cols={[["Department", "name"], ["Activities", "activities"], ["Calls", "calls"], ["Meetings", "meetings"], ["New leads", "new_leads"], ["Tasks done", "tasks_completed"]]} />,
  sales_progress: ({ w }) => <Rows rows={w.rows} cols={[["Department", "name"], ["New", "new"], ["Qualified", "qualified"], ["Won", "won"], ["Won value", "won_value", (r) => rs(r.won_value)], ["Conversion", "conversion", (r) => pct(r.conversion)]]} />,
  service: ({ w }) => (
    <Stats>
      <Mini label="Open tickets" value={w.open} hint={`${w.urgent} urgent or high`} />
      <Mini label="Past SLA" value={w.breached} tone={w.breached ? "danger" : undefined} />
      <Mini label="Waiting on client" value={w.waiting_on_client} hint="Deliverables submitted" />
      <Mini label="CSAT (30 days)" value={w.csat_30d ?? "—"} />
    </Stats>
  ),
  admissions: ({ w }) => (
    <>
      <Stats>
        <Mini label="Academy registrations" value={w.academy.registered_month} hint="this month" />
        <Mini label="Academy confirmed" value={w.academy.confirmed_month} hint="this month" />
        <Mini label="Education offers" value={w.education.offers_month} hint="this month" />
        <Mini label="Education confirmed" value={w.education.confirmed_month} hint="this month" />
      </Stats>
      <Rows rows={w.academy.confirmed_by_academy} cols={[["Academy", "name"], ["Confirmed this month", "n"]]} />
    </>
  ),
  recruitment: ({ w }) => (
    <>
      <Stats>
        <Mini label="Placements this month" value={w.placements_month} /><Mini label="Placements this year" value={w.placements_year} />
        <Mini label="Joined this month" value={w.joined_month} /><Mini label="Academy placed (year)" value={w.academy_placed_year} />
      </Stats>
      <div className="flex flex-wrap gap-1.5">{Object.entries(w.pipeline ?? {}).map(([k, v]) => <Badge key={k} tone="neutral">{k.replaceAll("_", " ").toLowerCase()} · {String(v)}</Badge>)}</div>
    </>
  ),
  projects: ({ w }) => (
    <>
      <Stats><Mini label="Active" value={w.active} /><Mini label="Overdue" value={w.overdue} tone={w.overdue ? "danger" : undefined} /><Mini label="Overdue tasks" value={w.overdue_tasks} /><Mini label="Delivered this year" value={w.delivered_year} /></Stats>
      <Rows rows={w.projects} cols={[["Project", "name", (r) => <Link className="hover:underline" href={`/projects/${r.id}`}>{r.name}</Link>], ["Client", "client", undefined, false], ["Due", "due_date", (r) => <span className={r.overdue ? "text-danger-fg" : ""}>{r.due_date ? fmtDate(r.due_date, "d MMM") : "—"}</span>], ["Progress", "progress", (r) => pct(r.progress)]]} />
    </>
  ),
  approvals: ({ w }) => (
    <>
      <Stats><Mini label="Pending" value={w.pending} /><Mini label="Amount waiting" value={rs(w.amount)} /><Mini label="Over 3 days" value={w.over_3_days} tone={w.over_3_days ? "danger" : undefined} /><Mini label="Oldest" value={w.oldest_days === null ? "—" : `${w.oldest_days}d`} /></Stats>
      <div className="flex flex-wrap gap-1.5">{(w.by_kind ?? []).map((k: W) => <Badge key={k.kind} tone="neutral">{String(k.kind).replaceAll("_", " ").toLowerCase()} · {k.n}</Badge>)}</div>
    </>
  ),
  issues: ({ w }) => !w.rows?.length ? <p className="text-[14px] text-muted">Nothing needs attention right now.</p> : (
    <ul className="divide-y divide-border">{w.rows.map((r: W) => (
      <li key={r.key}><Link href={r.link} className="flex items-center gap-3 py-2 text-[14px] hover:bg-hover"><WarningIcon className="size-4 text-danger-fg" /><span className="flex-1">{r.label}</span><span className="font-semibold tabular">{r.count}</span></Link></li>
    ))}</ul>
  ),
};

interface Grants { widgets: { key: string; label: string; board: string }[]; grants: { user: { id: number; name: string }; widgets: string[] }[] }

/** Role administrators grant directors individual widgets of the company dashboards. */
function Access() {
  const qc = useQueryClient();
  const people = usePeoplePicker();
  const q = useQuery({ queryKey: ["dashboard-grants"], queryFn: () => api.get<Grants>("/dashboards/grants") });
  const [user, setUser] = useState("");
  const [sel, setSel] = useState<string[] | null>(null);
  const current = q.data?.grants.find((g) => String(g.user.id) === user)?.widgets ?? [];
  const chosen = sel ?? current;
  const save = useMutation({
    mutationFn: () => api.put("/dashboards/grants", { user_id: Number(user), widgets: chosen }),
    onSuccess: () => { toast.success("Access saved"); setSel(null); qc.invalidateQueries({ queryKey: ["dashboard-grants"] }); },
  });
  if (q.isError) return <EmptyState title="Not available" description={errorMessage(q.error)} />;
  if (!q.data) return <Skeleton className="h-64" />;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <div>
        <div className="mb-3 flex items-center gap-2">
          <FilterSelect label="Person" value={user} onChange={(v) => { setUser(v); setSel(null); }}><option value="">Choose a director…</option>{(people.data ?? []).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}</FilterSelect>
          {user && <Button size="sm" variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button>}
        </div>
        {user ? (
          <div className="grid gap-4 sm:grid-cols-2">
            {(["ceo", "coo"] as const).map((b) => (
              <div key={b}>
                <h3 className="mb-2 text-[14px] font-semibold">{b === "ceo" ? "Company (CEO)" : "Operations (COO)"}</h3>
                {q.data.widgets.filter((x) => x.board === b || (x.board === "both" && b === "ceo")).map((x) => (
                  <label key={x.key} className="flex items-center gap-2 py-1 text-[14px]">
                    <Checkbox checked={chosen.includes(x.key)} onChange={(e) => setSel(e.target.checked ? [...chosen, x.key] : chosen.filter((k) => k !== x.key))} />
                    {x.label}{x.board === "both" && <span className="text-[12px] text-subtle">(both)</span>}
                  </label>
                ))}
              </div>
            ))}
          </div>
        ) : <p className="text-[14px] text-muted">People with company-wide dashboard access see everything. Choose someone else to grant individual widgets.</p>}
      </div>
      <div>
        <h3 className="mb-2 text-[14px] font-semibold">Current grants</h3>
        {q.data.grants.length === 0 ? <p className="text-[13px] text-subtle">None yet.</p> : (
          <ul className="space-y-2 text-[13px]">{q.data.grants.map((g) => <li key={g.user.id}><button type="button" className="font-medium hover:underline" onClick={() => { setUser(String(g.user.id)); setSel(null); }}>{g.user.name}</button><div className="text-subtle">{g.widgets.length} widgets</div></li>)}</ul>
        )}
      </div>
    </div>
  );
}

