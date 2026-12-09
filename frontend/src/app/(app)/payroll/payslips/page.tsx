"use client";

import { Suspense, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { CoinsIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import type { Payslip } from "@/lib/hr";
import { useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { EmptyState, FilterSelect, PageHeader, Segmented, Skeleton, ViewBar } from "@/components/ui/misc";
import { PayslipSheet, PayslipTable } from "@/features/hr/payslip";
import { PayrollTabs } from "@/features/hr/ui";

export default function PayslipsPage() {
  return <Suspense fallback={<Skeleton className="h-64" />}><Payslips /></Suspense>;
}

function Payslips() {
  const me = useMe();
  const router = useRouter();
  const params = useSearchParams();
  const open = params.get("open") ? Number(params.get("open")) : null;
  const staff = me.capabilities.view_payroll;
  const [who, setWho] = useState<"mine" | "all">("mine");
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const mine = !staff || who === "mine";
  const q = useQuery({
    queryKey: ["payslips", who, year],
    queryFn: () => api.get<Paginated<Payslip>>("/payroll/payslips", { mine: mine ? "1" : undefined, year, page_size: 200 }),
  });
  const rows = q.data?.results ?? [];
  const y = new Date().getFullYear();
  return (
    <div>
      <PageHeader icon={<CoinsIcon />} title={staff ? "Payslips" : "My payslips"} description="Payslips appear once the month's payroll is approved.">
        <PayrollTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        {staff && <Segmented value={who} onChange={setWho} options={[{ value: "mine", label: "Mine" }, { value: "all", label: "Everyone" }]} />}
        <FilterSelect label="Year" value={year} onChange={setYear}>{[y, y - 1, y - 2].map((v) => <option key={v} value={v}>{v}</option>)}</FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load payslips" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-48" /> : rows.length === 0 ? (
        <EmptyState icon={<CoinsIcon />} title={`No payslips in ${year}`} />
      ) : <PayslipTable rows={rows} onOpen={(id) => router.replace(`/payroll/payslips?open=${id}`)} showPerson={!mine} />}
      <PayslipSheet id={open} onClose={() => router.replace("/payroll/payslips")} />
    </div>
  );
}
