"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  AddressBookIcon, BriefcaseIcon, CircleHalfIcon, ClockIcon, CurrencyInrIcon, FolderSimpleIcon, PlusIcon, TextTIcon, UserIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { fmtHours, fmtMoney } from "@/lib/format";
import { CLIENT_STATUS } from "@/lib/meta";
import type { Client, ClientStatus, Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { ClientFormDialog } from "@/features/clients/client-form";

export default function ClientsPage() {
  return <RequireCapability cap="view_clients"><Clients /></RequireCapability>;
}

function Clients() {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [adding, setAdding] = useState(false);
  const q = useDebounced(search);
  const list = useQuery({ queryKey: ["clients", q, status], queryFn: () => api.get<Paginated<Client>>("/clients", { search: q, status, page_size: 200 }) });
  return (
    <div>
      <PageHeader icon={<BriefcaseIcon />} title="Clients" description="Accounts, contacts and the work you do for them."
      >
        <ViewBar views={
          <FilterSelect label="Status" value={status} onChange={setStatus}>
            <option value="">All statuses</option>
            {(Object.keys(CLIENT_STATUS) as ClientStatus[]).map((s) => <option key={s} value={s}>{CLIENT_STATUS[s].label}</option>)}
          </FilterSelect>
        }>
          <SearchInput value={search} onChange={setSearch} placeholder="Search clients" />
          <Button variant="primary" size="sm" onClick={() => setAdding(true)}><PlusIcon /> New</Button>
        </ViewBar>
      </PageHeader>
      <div className="-mt-3">
        {!list.data ? <Skeleton className="h-60" /> : list.data.results.length === 0 ? <EmptyState icon={<BriefcaseIcon />} title="No clients found" /> : (
          <Table hide={{ md: [3, 4, 5, 7], xl: [6] }}>
            <thead><tr><Th icon={<TextTIcon />}>Client</Th><Th icon={<CircleHalfIcon />}>Status</Th><Th icon={<UserIcon />}>Account manager</Th><Th icon={<AddressBookIcon />}>Contact</Th><Th icon={<FolderSimpleIcon />} align="right">Projects</Th><Th icon={<ClockIcon />} align="right">Hours</Th><Th icon={<CurrencyInrIcon />} align="right">Retainer / mo</Th></tr></thead>
            <tbody>
              {list.data.results.map((c) => (
                <Tr key={c.id} onClick={() => router.push(`/clients/${c.id}`)}>
                  <Td>
                    <span className="flex items-center gap-2 whitespace-nowrap">
                      <span className="flex size-5 shrink-0 items-center justify-center rounded-md bg-[var(--c-gray-tag)] text-[10px] font-semibold text-muted">{c.name[0].toUpperCase()}</span>
                      <span className="font-medium">{c.name}</span>
                      <span className="hidden text-[12px] text-muted xl:inline">{c.industry}</span>
                    </span>
                  </Td>
                  <Td><Badge tone={CLIENT_STATUS[c.status].tone} dot>{CLIENT_STATUS[c.status].label}</Badge></Td>
                  <Td className="whitespace-nowrap">{c.account_manager ? <span className="flex items-center gap-1.5"><Avatar user={c.account_manager} size="xs" />{c.account_manager.full_name}</span> : "—"}</Td>
                  <Td className="whitespace-nowrap">{c.contact_name || <span className="text-subtle">—</span>}</Td>
                  <Td align="right">{c.active_project_count}<span className="text-muted"> / {c.project_count}</span></Td>
                  <Td align="right">{fmtHours(c.logged_minutes)}</Td>
                  <Td align="right">{Number(c.monthly_retainer) ? fmtMoney(c.monthly_retainer) : "—"}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
      <ClientFormDialog open={adding} onOpenChange={setAdding} />
    </div>
  );
}
