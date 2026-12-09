"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon, TreeStructureIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, isoDate } from "@/lib/format";
import { useOnChange } from "@/lib/hooks";
import { ACCOUNT_TYPE, type AccountLedger, type AccountType } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Button } from "@/components/ui/button";
import { Dialog, Sheet } from "@/components/ui/dialog";
import { Field, Input, Select } from "@/components/ui/input";
import { EmptyState, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { errorsOf, type Errors } from "@/features/it/common";
import { FinanceTabs, Money, fyStart, useAccounts } from "@/features/finance/ui";

export default function AccountsPage() {
  return <RequireCapability cap="view_finance_company"><Suspense fallback={<Skeleton className="h-96" />}><Accounts /></Suspense></RequireCapability>;
}

function Accounts() {
  const params = useSearchParams();
  const [search, setSearch] = useState("");
  const [ledgerId, setLedgerId] = useState<number | null>(params.get("ledger") ? Number(params.get("ledger")) : null);
  const [creating, setCreating] = useState(false);
  const canEdit = usePermission("finance.edit", "all");
  const q = useAccounts();
  const needle = search.trim().toLowerCase();
  const rows = (q.data ?? []).filter((a) => !needle || a.code.includes(needle) || a.name.toLowerCase().includes(needle));
  return (
    <div>
      <PageHeader icon={<TreeStructureIcon />} title="Chart of accounts" description="Balances to date. Accounts with a system role are used by automatic postings and can't be deleted."
        actions={canEdit ? <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> New account</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3"><SearchInput value={search} onChange={setSearch} placeholder="Code or name" /></ViewBar>
      {q.isError ? <EmptyState title="Couldn't load the chart" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-96" /> : (
        <div className="flex flex-col gap-8">
          {(Object.keys(ACCOUNT_TYPE) as AccountType[]).map((t) => {
            const list = rows.filter((a) => a.type === t);
            if (!list.length) return null;
            return (
              <section key={t}>
                <h2 className="mb-2 text-[18px] font-semibold">{ACCOUNT_TYPE[t]}</h2>
                <Table hide={{ sm: [2] }}>
                  <thead><tr><Th className="w-[90px]">Code</Th><Th>Account</Th><Th>Group</Th><Th align="right">Balance</Th></tr></thead>
                  <tbody>
                    {list.map((a) => (
                      <Tr key={a.id} onClick={() => setLedgerId(a.id)}>
                        <Td className="font-mono text-[13px] text-muted">{a.code}</Td>
                        <Td className={a.is_active ? "font-medium" : "text-subtle line-through"}>{a.name}{a.system_key && <span className="ml-1.5 text-[11px] text-subtle">system</span>}</Td>
                        <Td className="text-muted">{a.group || "—"}</Td>
                        <Td align="right">{a.balance === null ? "—" : <Money value={a.balance} />}</Td>
                      </Tr>
                    ))}
                  </tbody>
                </Table>
              </section>
            );
          })}
        </div>
      )}
      <LedgerSheet id={ledgerId} onClose={() => setLedgerId(null)} />
      <AccountDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function LedgerSheet({ id, onClose }: { id: number | null; onClose: () => void }) {
  const [from, setFrom] = useState(fyStart());
  const [to, setTo] = useState(isoDate(new Date()));
  const q = useQuery({ queryKey: ["fin-ledger", id, from, to], queryFn: () => api.get<AccountLedger>(`/finance/accounts/${id}/ledger`, { from, to }), enabled: !!id });
  const l = q.data;
  return (
    <Sheet open={!!id} onOpenChange={(o) => !o && onClose()} label="Account ledger">
      <div className="overflow-y-auto p-6 scrollbar-thin">
        {!l ? <Skeleton className="h-64" /> : (
          <>
            <h2 className="text-[24px] font-bold">{l.account.name}</h2>
            <p className="mt-1 text-muted">{l.account.code} · {ACCOUNT_TYPE[l.account.type]}</p>
            <div className="mt-4 flex flex-wrap items-end gap-2">
              <Field label="From"><Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
              <Field label="To"><Input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></Field>
            </div>
            <Table className="mt-4">
              <thead><tr><Th>Date</Th><Th>Entry</Th><Th align="right">Debit</Th><Th align="right">Credit</Th><Th align="right">Balance</Th></tr></thead>
              <tbody>
                <Tr><Td className="text-muted" colSpan={4}>Opening balance</Td><Td align="right"><Money value={l.opening} /></Td></Tr>
                {l.rows.map((r, i) => (
                  <Tr key={i}>
                    <Td className="text-muted">{fmtDate(r.date, "d MMM")}</Td>
                    <Td><Link href={`/finance/journals?open=${r.entry_id}`} className="font-medium hover:underline">{r.number}</Link><div className="max-w-[260px] truncate text-[12px] text-subtle">{r.party ? `${r.party} · ` : ""}{r.narration}</div></Td>
                    <Td align="right">{Number(r.debit) ? <Money value={r.debit} /> : ""}</Td>
                    <Td align="right">{Number(r.credit) ? <Money value={r.credit} /> : ""}</Td>
                    <Td align="right"><Money value={r.balance} /></Td>
                  </Tr>
                ))}
                <Tr><Td className="font-medium" colSpan={4}>Closing balance</Td><Td align="right"><Money value={l.closing} strong /></Td></Tr>
              </tbody>
            </Table>
          </>
        )}
      </div>
    </Sheet>
  );
}

function AccountDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const qc = useQueryClient();
  const blank = { code: "", name: "", type: "EXPENSE", kind: "GENERAL", group: "", bank_name: "", account_number: "", ifsc: "", description: "" };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Errors>({});
  useOnChange(open, () => { setF(blank); setErrors({}); });
  const save = useMutation({
    mutationFn: () => api.post("/finance/accounts", f),
    meta: { form: true },
    onSuccess: () => { toast.success("Account added"); qc.invalidateQueries({ queryKey: ["fin-accounts"] }); onOpenChange(false); },
    onError: (e) => setErrors(errorsOf(e)),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  const bank = f.kind === "BANK";
  return (
    <Dialog open={open} onOpenChange={onOpenChange} size="sm" title="New account"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="acc-form" loading={save.isPending}>Add</Button></>}>
      <form id="acc-form" className="grid gap-3 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        {errors.detail && <p className="text-[13px] text-danger-fg sm:col-span-2">{errors.detail}</p>}
        <Field label="Code" required error={errors.code} hint="3–6 digits"><Input value={f.code} onChange={set("code")} inputMode="numeric" /></Field>
        <Field label="Type" error={errors.type}><Select value={f.type} onChange={set("type")}>{Object.entries(ACCOUNT_TYPE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></Field>
        <Field label="Name" required error={errors.name} className="sm:col-span-2"><Input value={f.name} onChange={set("name")} /></Field>
        <Field label="Kind" error={errors.kind}><Select value={f.kind} onChange={set("kind")}><option value="GENERAL">General</option><option value="BANK">Bank account</option><option value="CASH">Cash</option><option value="PETTY_CASH">Petty cash</option></Select></Field>
        <Field label="Group" error={errors.group}><Input value={f.group} onChange={set("group")} placeholder="e.g. Office expenses" /></Field>
        {bank && <>
          <Field label="Bank" error={errors.bank_name}><Input value={f.bank_name} onChange={set("bank_name")} /></Field>
          <Field label="IFSC" error={errors.ifsc}><Input value={f.ifsc} onChange={set("ifsc")} /></Field>
          <Field label="Account number" error={errors.account_number} className="sm:col-span-2" hint="Only the last four digits are shown afterwards"><Input value={f.account_number} onChange={set("account_number")} /></Field>
        </>}
      </form>
    </Dialog>
  );
}
