"use client";

/** Quotations, contracts and support tickets shown on a lead or client page. */
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { PlusIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import type { Contract, QuotationRow, Ticket } from "@/lib/it";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";
import { TicketTable } from "@/features/support/tickets";
import { ContractTable, NewQuotationDialog, QuotationTable } from "./sales";

function Heading({ title, action }: { title: string; action?: React.ReactNode }) {
  return <div className="mb-2 flex items-center justify-between gap-2"><h2 className="text-[20px] font-semibold">{title}</h2>{action}</div>;
}

export function LeadQuotations({ lead }: { lead: { id: number; name: string; company?: string } }) {
  const me = useMe();
  const [creating, setCreating] = useState(false);
  const on = !!me.features?.["it-projects"] && me.capabilities.view_sales;
  const q = useQuery({ queryKey: ["quotations", "lead", lead.id], queryFn: () => api.get<Paginated<QuotationRow>>("/sales/quotations", { lead: lead.id, page_size: 50 }), enabled: on });
  if (!on) return null;
  const rows = q.data?.results ?? [];
  if (q.data && !rows.length && !hasPermission(me, "sales.create")) return null;
  return (
    <section className="mt-10">
      <Heading title="Quotations" action={hasPermission(me, "sales.create") && <Button size="sm" onClick={() => setCreating(true)}><PlusIcon /> Quotation</Button>} />
      {!q.data ? <Skeleton className="h-20" /> : rows.length ? <QuotationTable rows={rows} showParty={false} /> : <p className="text-[14px] text-subtle">No quotations yet.</p>}
      <NewQuotationDialog open={creating} onOpenChange={setCreating} defaults={{ lead: { id: lead.id, name: lead.company || lead.name } }} />
    </section>
  );
}

export function ClientCommercials({ client }: { client: { id: number; name: string } }) {
  const me = useMe();
  const it = !!me.features?.["it-projects"];
  const sales = it && me.capabilities.view_sales;
  const support = it && me.capabilities.view_support;
  const quotes = useQuery({ queryKey: ["quotations", "client", client.id], queryFn: () => api.get<Paginated<QuotationRow>>("/sales/quotations", { client: client.id, page_size: 50 }), enabled: sales });
  const contracts = useQuery({ queryKey: ["contracts", "client", client.id], queryFn: () => api.get<Paginated<Contract>>("/sales/contracts", { client: client.id, page_size: 50 }), enabled: sales });
  const tickets = useQuery({ queryKey: ["tickets", "client", client.id], queryFn: () => api.get<Paginated<Ticket>>("/support/tickets", { client: client.id, open: 1, page_size: 50 }), enabled: support });
  return (
    <>
      {sales && (quotes.data?.results.length ?? 0) > 0 && <section className="mt-10"><Heading title="Quotations" /><QuotationTable rows={quotes.data!.results} showParty={false} /></section>}
      {sales && (contracts.data?.results.length ?? 0) > 0 && <section className="mt-10"><Heading title="Contracts" /><ContractTable rows={contracts.data!.results} /></section>}
      {support && (tickets.data?.results.length ?? 0) > 0 && <section className="mt-10"><Heading title="Open support tickets" /><TicketTable tickets={tickets.data!.results} /></section>}
    </>
  );
}
