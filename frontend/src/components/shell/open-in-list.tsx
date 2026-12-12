"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useRouteParam } from "@/lib/route-param";

/** A record's own URL (search results, notifications, the audit log) that opens the record in its list page,
 *  e.g. /finance/bills/12 → /finance/bills?open=12. Done in the browser so it also works in the static export. */
export function OpenInList({ list, param = "open" }: { list: string; param?: string }) {
  const id = useRouteParam();
  const router = useRouter();
  useEffect(() => {
    router.replace(`${list}?${param}=${encodeURIComponent(id)}`);
  }, [router, list, param, id]);
  return null;
}
