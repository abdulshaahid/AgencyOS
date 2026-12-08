"use client";

import { Suspense, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { FileTextIcon, PlusIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { CONTRACT_KIND, CONTRACT_STATUS, QUOTATION_STATUS, type Contract, type ContractStatus, type QuotationRow, type QuotationStatus } from "@/lib/it";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { FilterSelect, PageHeader, SearchInput, Skeleton, Tabs, ViewBar } from "@/components/ui/misc";
import { Figure, Figures, Money } from "@/features/it/common";
import { ContractDialog, ContractTable, NewQuotationDialog, QuotationTable } from "@/features/sales/sales";

export default function QuotationsPage() {
  return (
    <RequireCapability cap="view_sales">
      <Suspense fallback={<Skeleton className="h-96" />}><Sales /></Suspense>
    </RequireCapability>
  );
}

interface Summary { by_status: Partial<Record<QuotationStatus, { count: number; value: string }>>; win_rate: number | null; accepted_value: string }

function Sales() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const tab = params.get("tab") === "contracts" ? "contracts" : "quotations";
  const [creating, setCreating] = useState(false);
  const canCreate = hasPermission(me, "sales.create");
  return (
    <div>
      <PageHeader icon={<FileTextIcon />} title="Quotations & contracts" description="Priced proposals with GST and a payment plan, approved before they go out; and the contracts that follow."
        actions={canCreate && <Button variant="primary" size="sm" onClick={() => setCreating(true)}><PlusIcon /> {tab === "contracts" ? "New contract" : "New quotation"}</Button>}>
        <Tabs value={tab} onValueChange={(v) => router.replace(`${pathname}?tab=${v}`, { scroll: false })} items={[{ value: "quotations", label: "Quotations" }, { value: "contracts", label: "Contracts" }]} />
      </PageHeader>
      <div key={tab} className="animate-fade">{tab === "quotations" ? <Quotations /> : <Contracts />}</div>
      <NewQuotationDialog open={creating && tab === "quotations"} onOpenChange={setCreating} />
      <ContractDialog open={creating && tab === "contracts"} onOpenChange={setCreating} />
    </div>
  );
}

function Quotations() {
  const [status, setStatus] = useState("open");
  const [search, setSearch] = useState("");
  const s = useDebounced(search);
  const summary = useQuery({ queryKey: ["quotations", "summary"], queryFn: () => api.get<Summary>("/sales/quotations/summary") });
  const list = useQuery({
    queryKey: ["quotations", status, s],
    queryFn: () => api.get<Paginated<QuotationRow>>("/sales/quotations", { ...(status === "open" ? { open: 1 } : status ? { status } : {}), search: s || undefined, page_size: 100 }),
    placeholderData: (p) => p,
  });
  const by = summary.data?.by_status ?? {};
  const sum = (keys: QuotationStatus[]) => keys.reduce((a, k) => ({ count: a.count + (by[k]?.count ?? 0), value: a.value + Number(by[k]?.value ?? 0) }), { count: 0, value: 0 });
  const pipeline = sum(["APPROVED", "SENT"]);
  return (
    <div>
      {summary.data && (
        <Figures className="mb-6">
          <Figure label="Awaiting approval" value={by.PENDING_APPROVAL?.count ?? 0} hint={by.DRAFT?.count ? `${by.DRAFT.count} draft${by.DRAFT.count === 1 ? "" : "s"}` : undefined} />
          <Figure label="Out with clients" value={<Money value={pipeline.value} />} hint={`${pipeline.count} quotation${pipeline.count === 1 ? "" : "s"}`} />
          <Figure label="Won" value={<Money value={summary.data.accepted_value} />} hint={`${by.ACCEPTED?.count ?? 0} accepted`} />
          <Figure label="Win rate" value={summary.data.win_rate != null ? `${summary.data.win_rate}%` : "—"} hint="Of quotations sent" />
        </Figures>
      )}
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Number, title or client" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="open">Open</option><option value="">All</option>
          {(Object.keys(QUOTATION_STATUS) as QuotationStatus[]).map((k) => <option key={k} value={k}>{QUOTATION_STATUS[k].label}</option>)}
        </FilterSelect>
      </ViewBar>
      {!list.data ? <Skeleton className="h-64" /> : <QuotationTable rows={list.data.results} />}
    </div>
  );
}

function Contracts() {
  const [status, setStatus] = useState("");
  const [kind, setKind] = useState("");
  const list = useQuery({
    queryKey: ["contracts", status, kind],
    queryFn: () => api.get<Paginated<Contract>>("/sales/contracts", { status: status || undefined, kind: kind || undefined, page_size: 100 }),
  });
  return (
    <div>
      <ViewBar className="mb-3">
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="">Any status</option>{(Object.keys(CONTRACT_STATUS) as ContractStatus[]).map((k) => <option key={k} value={k}>{CONTRACT_STATUS[k].label}</option>)}</FilterSelect>
        <FilterSelect label="Type" value={kind} onChange={setKind}><option value="">Any type</option>{Object.entries(CONTRACT_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</FilterSelect>
      </ViewBar>
      {!list.data ? <Skeleton className="h-64" /> : <ContractTable rows={list.data.results} />}
    </div>
  );
}
