"use client";

import { usePathname, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatINR } from "@/lib/format";
import { ACCOUNT_TYPE, type Account, type AccountType, num } from "@/lib/finance";
import { hasPermission, useMe } from "@/lib/session";
import { Tabs } from "@/components/ui/misc";
import { Select } from "@/components/ui/input";

const SECTIONS = [
  ["/finance", "Overview", "view"], ["/finance/invoices", "Invoices", "view"], ["/finance/receipts", "Receipts", "view"],
  ["/finance/bills", "Bills", "view"], ["/finance/payments", "Payments", "view"], ["/finance/journals", "Journals", "view"],
  ["/finance/accounts", "Chart of accounts", "company"], ["/finance/reports", "Statements", "view"],
  ["/finance/budgets", "Budgets", "view"], ["/finance/payment-links", "Payment links", "view"],
  ["/finance/commissions", "Commissions", "any"], ["/finance/periods", "Periods", "company"],
] as const;

/** Section tabs across the finance pages. Company-only pages are hidden from department-scoped staff. */
export function FinanceTabs() {
  const router = useRouter();
  const pathname = usePathname();
  const me = useMe();
  const company = hasPermission(me, "finance.view", "all");
  const fin = hasPermission(me, "finance.view");
  const items = SECTIONS.filter(([, , need]) => need === "any" || (need === "view" ? fin : company));
  const active = [...items].reverse().find(([href]) => pathname === href || pathname.startsWith(href + "/"))?.[0] ?? items[0][0];
  return <Tabs value={active} onValueChange={(v) => router.push(v)} items={items.map(([value, label]) => ({ value, label }))} />;
}

export function useAccounts(enabled = true) {
  return useQuery({
    queryKey: ["fin-accounts"],
    queryFn: () => api.get<Account[]>("/finance/accounts", { page_size: 500 }),
    select: (d: Account[] | { results: Account[] }) => (Array.isArray(d) ? d : d.results),
    staleTime: 5 * 60_000,
    enabled,
  });
}

/** Grouped account dropdown. `types` limits the choice (e.g. ["INCOME"]); `money` limits to bank and cash. */
export function AccountSelect({
  value, onChange, types, money, placeholder = "Choose an account", className, allowEmpty,
}: {
  value: number | null | ""; onChange: (id: number | null) => void; types?: AccountType[]; money?: boolean;
  placeholder?: string; className?: string; allowEmpty?: boolean;
}) {
  const q = useAccounts();
  const rows = (q.data ?? []).filter((a) => a.is_active && (!types || types.includes(a.type))
    && (!money || ["BANK", "CASH", "PETTY_CASH"].includes(a.kind)));
  const groups = (Object.keys(ACCOUNT_TYPE) as AccountType[]).map((t) => [t, rows.filter((a) => a.type === t)] as const)
    .filter(([, r]) => r.length);
  return (
    <Select className={className} value={value ?? ""} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}>
      <option value="" disabled={!allowEmpty}>{q.isLoading ? "Loading…" : placeholder}</option>
      {groups.map(([t, r]) => (
        <optgroup key={t} label={ACCOUNT_TYPE[t]}>
          {r.map((a) => <option key={a.id} value={a.id}>{a.code} · {a.name}</option>)}
        </optgroup>
      ))}
    </Select>
  );
}

/** Right-aligned rupee amount; negatives in red, zero muted. */
export function Money({ value, className, strong, decimals = 2 }: { value: string | number | null | undefined; className?: string; strong?: boolean; decimals?: 0 | 2 }) {
  const n = num(value);
  return (
    <span className={cn("tabular", n < 0 && "text-danger-fg", n === 0 && "text-subtle", strong && "font-semibold", className)}>
      {formatINR(n, { decimals })}
    </span>
  );
}

export const FY_START_MONTH = 4;

/** Indian financial year label for a date, e.g. 2026-27. */
export function fyLabel(d = new Date()) {
  const y = d.getMonth() + 1 >= FY_START_MONTH ? d.getFullYear() : d.getFullYear() - 1;
  return `${y}-${String((y + 1) % 100).padStart(2, "0")}`;
}

export function fyStart(d = new Date()) {
  const y = d.getMonth() + 1 >= FY_START_MONTH ? d.getFullYear() : d.getFullYear() - 1;
  return `${y}-04-01`;
}
