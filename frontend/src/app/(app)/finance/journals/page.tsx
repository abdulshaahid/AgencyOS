"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpenTextIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate, fmtRelative } from "@/lib/format";
import { useDebounced } from "@/lib/hooks";
import { ENTRY_KIND, JOURNAL_STATUS, type Journal } from "@/lib/finance";
import { usePermission } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/dialog";
import { ConfirmDialog, EmptyState, FilterSelect, PageHeader, Prop, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { JournalDialog } from "@/features/finance/dialogs";
import { FinanceTabs, Money } from "@/features/finance/ui";

export default function JournalsPage() {
  return <RequireCapability cap="view_finance"><Suspense fallback={<Skeleton className="h-96" />}><Journals /></Suspense></RequireCapability>;
}

function Journals() {
  const params = useSearchParams();
  const qc = useQueryClient();
  const [kind, setKind] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [creating, setCreating] = useState(false);
  const [openId, setOpenId] = useState<number | null>(params.get("open") ? Number(params.get("open")) : null);
  const [reversing, setReversing] = useState(false);
  const canCreate = usePermission("finance.create");
  const canApprove = usePermission("finance.approve");
  const s = useDebounced(search);
  const q = useQuery({ queryKey: ["fin-journals", kind, status, s], queryFn: () => api.get<Paginated<Journal>>("/finance/journals", { kind: kind || undefined, status: status || undefined, search: s || undefined, page_size: 100 }) });
  const one = useQuery({ queryKey: ["fin-journal", openId], queryFn: () => api.get<Journal>(`/finance/journals/${openId}`), enabled: !!openId });
  const refresh = () => { qc.invalidateQueries({ queryKey: ["fin-journals"] }); qc.invalidateQueries({ queryKey: ["fin-journal"] }); };
  const post = useMutation({ mutationFn: (id: number) => api.post<Journal>(`/finance/journals/${id}/post`), onSuccess: (j) => { toast.success(j.status === "POSTED" ? "Posted" : "Sent for approval"); refresh(); } });
  const reverse = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => api.post(`/finance/journals/${id}/reverse`, { reason }),
    onSuccess: () => { toast.success("Reversal posted"); setReversing(false); refresh(); },
  });
  const rows = q.data?.results ?? [];
  const j = one.data;
  return (
    <div>
      <PageHeader icon={<BookOpenTextIcon />} title="Journals" description="Every posting in the books. Posted entries are locked; corrections are made with a reversal."
        actions={canCreate ? <Button variant="primary" onClick={() => setCreating(true)}><PlusIcon /> New journal</Button> : undefined}>
        <FinanceTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Number, narration or source" />
        <FilterSelect label="Type" value={kind} onChange={setKind}>
          <option value="">Any type</option>{Object.entries(ENTRY_KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </FilterSelect>
        <FilterSelect label="Status" value={status} onChange={setStatus}><option value="">Posted and drafts</option><option value="POSTED">Posted</option><option value="DRAFT">Drafts</option></FilterSelect>
      </ViewBar>
      {q.isError ? <EmptyState title="Couldn't load journals" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<BookOpenTextIcon />} title="No entries" />
      ) : (
        <Table hide={{ sm: [1, 4] }}>
          <thead><tr><Th>Number</Th><Th>Date</Th><Th>Narration</Th><Th align="right">Amount</Th><Th>Department</Th><Th>Status</Th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <Tr key={r.id} onClick={() => setOpenId(r.id)}>
                <Td className="font-medium">{r.number}<div className="text-[12px] text-subtle">{ENTRY_KIND[r.kind] ?? r.kind}</div></Td>
                <Td className="text-muted">{fmtDate(r.date, "d MMM yy")}</Td>
                <Td className="max-w-[360px] truncate">{r.narration}{r.reversed_by && <span className="ml-1.5 text-[12px] text-subtle">reversed by {r.reversed_by.number}</span>}</Td>
                <Td align="right"><Money value={r.total} /></Td>
                <Td className="text-muted">{r.department?.code ?? "—"}</Td>
                <Td><Badge tone={JOURNAL_STATUS[r.status].tone}>{r.status === "DRAFT" && r.approval_id ? "Awaiting approval" : JOURNAL_STATUS[r.status].label}</Badge></Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
      <Sheet open={!!openId} onOpenChange={(o) => !o && setOpenId(null)} label="Journal entry">
        {!j ? <Skeleton className="m-6 h-64" /> : (
          <div className="overflow-y-auto p-6 scrollbar-thin">
            <h2 className="text-[24px] font-bold">{j.number} <Badge tone={JOURNAL_STATUS[j.status].tone} className="align-middle">{JOURNAL_STATUS[j.status].label}</Badge></h2>
            <p className="mt-1 text-muted">{j.narration}</p>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {j.status === "DRAFT" && !j.approval_id && canCreate && <Button variant="primary" loading={post.isPending} onClick={() => post.mutate(j.id)}>{canApprove ? "Post" : "Submit for approval"}</Button>}
              {j.status === "POSTED" && !j.reversed_by && !j.reverses && canApprove && <Button variant="danger" onClick={() => setReversing(true)}>Reverse</Button>}
              {j.source_link && <Link href={j.source_link}><Button>Open {j.source_label || "source"}</Button></Link>}
            </div>
            <div className="mt-5 grid grid-cols-2 gap-3 text-[14px]">
              <Prop label="Date">{fmtDate(j.date)}</Prop><Prop label="Type">{ENTRY_KIND[j.kind] ?? j.kind}</Prop>
              <Prop label="Department">{j.department?.name ?? "—"}{j.business_unit && ` · ${j.business_unit.name}`}</Prop>
              <Prop label="Posted">{j.posted_at ? `${fmtRelative(j.posted_at)} by ${j.posted_by?.full_name ?? "the system"}` : "Not yet"}</Prop>
              {j.reverses && <Prop label="Reverses">{j.reverses.number}</Prop>}
              {j.reversed_by && <Prop label="Reversed by">{j.reversed_by.number}</Prop>}
              {j.reason && <Prop label="Reason">{j.reason}</Prop>}
            </div>
            <Table className="mt-5">
              <thead><tr><Th>Account</Th><Th>Party</Th><Th align="right">Debit</Th><Th align="right">Credit</Th></tr></thead>
              <tbody>
                {(j.lines ?? []).map((l) => (
                  <Tr key={l.id}>
                    <Td>{l.account.code} · {l.account.name}{l.description && <div className="text-[12px] text-subtle">{l.description}</div>}</Td>
                    <Td className="text-muted">{l.party_name || "—"}{l.department && <div className="text-[12px] text-subtle">{l.department.code}</div>}</Td>
                    <Td align="right">{Number(l.debit) ? <Money value={l.debit} /> : ""}</Td>
                    <Td align="right">{Number(l.credit) ? <Money value={l.credit} /> : ""}</Td>
                  </Tr>
                ))}
              </tbody>
            </Table>
          </div>
        )}
      </Sheet>
      <JournalDialog open={creating} onOpenChange={setCreating} />
      <ConfirmDialog open={reversing} onOpenChange={setReversing} title={`Reverse ${j?.number ?? ""}?`} danger confirmLabel="Post reversal"
        description="Posts an equal and opposite entry today. The original stays in the books." noteLabel="Reason" noteRequired
        loading={reverse.isPending} onConfirm={(reason) => j && reverse.mutate({ id: j.id, reason })} />
    </div>
  );
}
