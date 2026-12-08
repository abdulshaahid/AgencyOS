"use client";

import { Suspense } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { MegaphoneIcon } from "@phosphor-icons/react";
import { hasPermission, useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { PageHeader, Skeleton, Tabs } from "@/components/ui/misc";
import { Campaigns } from "@/features/marketing/campaigns";
import { Distribution } from "@/features/marketing/distribution";
import { Targets } from "@/features/marketing/targets";

export default function CentralSalesPage() {
  return (
    <RequireCapability cap="view_marketing">
      <Suspense fallback={<Skeleton className="h-96" />}><CentralSales /></Suspense>
    </RequireCapability>
  );
}

function CentralSales() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const items = [
    { value: "campaigns", label: "Campaigns" },
    { value: "distribution", label: "Lead distribution" },
    ...(hasPermission(me, "kpi.view") ? [{ value: "targets", label: "Targets" }] : []),
  ];
  const tab = items.some((i) => i.value === params.get("tab")) ? params.get("tab")! : "campaigns";
  return (
    <div>
      <PageHeader icon={<MegaphoneIcon />} title="Central Sales" description="Campaigns that generate leads for every division, how those leads are shared out, and the targets they count towards.">
        <Tabs value={tab} onValueChange={(v) => router.replace(`${pathname}?tab=${v}`, { scroll: false })} items={items} />
      </PageHeader>
      <div key={tab} className="animate-fade">
        {tab === "campaigns" && <Campaigns />}
        {tab === "distribution" && <Distribution />}
        {tab === "targets" && <Targets />}
      </div>
    </div>
  );
}
