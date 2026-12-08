"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AddressBookIcon, PlusIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import type { Contact } from "@/lib/crm";
import { useDebounced, useDepartments, useOnChange } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { CONTACT_KIND, ContactFormDialog } from "@/features/crm/contact-form";

const PAGE = 50;

export default function ContactsPage() {
  return <RequireCapability cap="view_contacts"><Contacts /></RequireCapability>;
}

function Contacts() {
  const me = useMe();
  const router = useRouter();
  const depts = useDepartments();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState("");
  const [dept, setDept] = useState("");
  const [page, setPage] = useState(1);
  const [creating, setCreating] = useState(false);
  const search = useDebounced(q);
  useOnChange(`${search}|${kind}|${dept}`, () => setPage(1));
  const list = useQuery({
    queryKey: ["contacts", search, kind, dept, page],
    queryFn: () => api.get<Paginated<Contact>>("/crm/contacts", { q: search || undefined, kind: kind || undefined, department: dept || undefined, page, page_size: PAGE }),
    placeholderData: (p) => p,
  });
  const rows = list.data?.results ?? [];
  const count = list.data?.count ?? 0;

  return (
    <div>
      <PageHeader icon={<AddressBookIcon />} title="Contacts" description="Every person the business deals with, once. The same contact can be a prospect in one division and a student in another."
        actions={hasPermission(me, "contacts.create") && <Button variant="primary" size="sm" onClick={() => setCreating(true)}><PlusIcon /> New</Button>}>
        <ViewBar>
          <SearchInput value={q} onChange={setQ} placeholder="Name, phone, email or company" />
          <FilterSelect label="Relationship" value={kind} onChange={setKind}>
            <option value="">Any relationship</option>
            {Object.entries(CONTACT_KIND).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </FilterSelect>
          <FilterSelect label="Department" value={dept} onChange={setDept}>
            <option value="">All departments</option>
            {(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </FilterSelect>
        </ViewBar>
      </PageHeader>
      {!list.data ? <Skeleton className="h-96" /> : !rows.length ? (
        <EmptyState icon={<AddressBookIcon />} title={search || kind || dept ? "No contacts match" : "No contacts yet"} description="Contacts are created automatically when leads come in, or add one yourself." />
      ) : (
        <>
          <Table hide={{ sm: [2, 3, 4], lg: [4] }}>
            <thead><tr><Th>Name</Th><Th>Phone</Th><Th>Email</Th><Th>City</Th><Th>Relationships</Th><Th align="right">Open leads</Th></tr></thead>
            <tbody>
              {rows.map((c) => (
                <Tr key={c.id} onClick={() => router.push(`/contacts/${c.id}`)}>
                  <Td className="font-medium">{c.name}{c.company && <span className="ml-1.5 font-normal text-muted">{c.company}</span>}</Td>
                  <Td className="tabular">{c.phone}</Td>
                  <Td className="max-w-56 truncate">{c.email}</Td>
                  <Td className="text-muted">{c.city}</Td>
                  <Td>
                    <span className="flex flex-wrap gap-1">
                      {c.relationships.filter((r) => r.is_active).map((r) => <Badge key={r.id} tone={r.kind === "STUDENT" || r.kind === "ALUMNI" ? "violet" : r.kind === "CUSTOMER" ? "green" : "neutral"}>{CONTACT_KIND[r.kind] ?? r.kind} · {r.business_unit?.code || r.department?.code}</Badge>)}
                    </span>
                  </Td>
                  <Td align="right" className="tabular">{c.open_leads || ""}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
          {count > PAGE && (
            <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
              <span className="tabular">{(page - 1) * PAGE + 1}–{Math.min(page * PAGE, count)} of {count}</span>
              <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button>
              <Button size="sm" variant="ghost" disabled={page * PAGE >= count} onClick={() => setPage(page + 1)}>Next</Button>
            </div>
          )}
        </>
      )}
      <ContactFormDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}
