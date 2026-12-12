"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  AddressBookIcon, BriefcaseIcon, CalendarIcon, CircleHalfIcon, ClockIcon, CurrencyInrIcon, EnvelopeIcon, FactoryIcon, FolderSimpleIcon, GlobeIcon, MapPinIcon, PencilSimpleIcon, PercentIcon, PhoneIcon, TextTIcon, TrashIcon, UserIcon,
} from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { fmtDate, fmtHours, fmtMoney, fmtShortDate } from "@/lib/format";
import { CLIENT_STATUS, PROJECT_STATUS } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { Client, Paginated, Project } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout, Progress } from "@/components/ui/card";
import { ConfirmDialog, EmptyState, Prop, Skeleton } from "@/components/ui/misc";
import { Crumb } from "@/components/shell/crumb";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { ClientFormDialog } from "@/features/clients/client-form";
import { ShareButton } from "@/features/records/share";
import { Attachments } from "@/features/records/attachments";
import { ClientCommercials } from "@/features/sales/related";
import { useRouteParam } from "@/lib/route-param";

export default function ClientPage() {
  return <RequireCapability cap="view_clients"><ClientDetail /></RequireCapability>;
}

function ClientDetail() {
  const id = useRouteParam();
  const cid = Number(id);
  const me = useMe();
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const client = useQuery({ queryKey: ["client", cid], queryFn: () => api.get<Client>(`/clients/${cid}`) });
  const projects = useQuery({ queryKey: ["projects", "client", cid], queryFn: () => api.get<Paginated<Project>>("/projects", { client: cid, page_size: 100 }) });
  const del = useMutation({ mutationFn: () => api.del(`/clients/${cid}`), onSuccess: () => { toast.success("Client deleted"); router.replace("/clients"); } });

  if (client.isError) return <EmptyState className="py-24" icon={<BriefcaseIcon />} title="Client not found" action={<Link href="/clients"><Button>Back to clients</Button></Link>} />;
  const c = client.data;
  if (!c) return <div className="space-y-4"><Skeleton className="size-[52px]" /><Skeleton className="h-12 w-72" /><Skeleton className="h-64 max-w-xl" /></div>;

  return (
    <div>
      <Crumb label={c.name} />
      <header>
        <span className="flex size-[52px] items-center justify-center rounded-lg bg-[var(--c-gray-tag)] text-[20px] font-semibold text-muted max-sm:size-10 max-sm:text-[16px]">{c.name[0].toUpperCase()}</span>
        <div className="mt-4 flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
          <h1 className="min-w-0 text-[32px] leading-[1.2] font-bold sm:text-[40px]">{c.name}</h1>
          <div className="flex gap-1">
            {hasPermission(me, "clients.delete") && <Button variant="ghost" size="sm" className="text-danger-fg" onClick={() => setDeleting(true)}><TrashIcon /> Delete</Button>}
            {c.can_edit && <ShareButton entity="clients.client" objectId={c.id} label={c.name} />}
            {c.can_edit && <Button variant="ghost" size="sm" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>}
          </div>
        </div>
      </header>

      <div className="mt-4 -ml-1.5 flex max-w-2xl flex-col">
        <Prop icon={<CircleHalfIcon />} label="Status"><Badge tone={CLIENT_STATUS[c.status].tone}>{CLIENT_STATUS[c.status].label}</Badge></Prop>
        {c.industry && <Prop icon={<FactoryIcon />} label="Industry">{c.industry}</Prop>}
        <Prop icon={<UserIcon />} label="Account manager">{c.account_manager ? <span className="flex items-center gap-1.5"><Avatar user={c.account_manager} size="xs" />{c.account_manager.full_name}</span> : <span className="text-subtle">Empty</span>}</Prop>
        <Prop icon={<FolderSimpleIcon />} label="Projects">{c.active_project_count} active <span className="ml-1 text-muted">· {c.project_count} total</span></Prop>
        <Prop icon={<ClockIcon />} label="Hours delivered"><span className="tabular">{fmtHours(c.logged_minutes)}</span></Prop>
        <Prop icon={<CurrencyInrIcon />} label="Monthly retainer">{Number(c.monthly_retainer) ? fmtMoney(c.monthly_retainer) : <span className="text-subtle">Empty</span>}</Prop>
        <Prop icon={<CalendarIcon />} label="Client since">{fmtDate(c.created_at, "MMMM yyyy")}</Prop>
        <Prop icon={<AddressBookIcon />} label="Contact">{c.contact_name || <span className="text-subtle">Empty</span>}</Prop>
        {c.contact_email && <Prop icon={<EnvelopeIcon />} label="Email"><a href={`mailto:${c.contact_email}`} className="truncate underline decoration-[var(--border-strong)] underline-offset-2">{c.contact_email}</a></Prop>}
        {c.contact_phone && <Prop icon={<PhoneIcon />} label="Phone">{c.contact_phone}</Prop>}
        {c.website && <Prop icon={<GlobeIcon />} label="Website"><a href={c.website} target="_blank" rel="noreferrer" className="truncate underline decoration-[var(--border-strong)] underline-offset-2">{c.website.replace(/^https?:\/\//, "")}</a></Prop>}
        {c.address && <Prop icon={<MapPinIcon />} label="Address"><span className="whitespace-pre-line">{c.address}</span></Prop>}
      </div>

      {c.notes && <Callout className="mt-6 max-w-3xl" icon={<BriefcaseIcon />}><p className="whitespace-pre-wrap">{c.notes}</p></Callout>}

      <div className="mt-10 max-w-3xl"><Attachments entity="clients.client" objectId={c.id} canUpload={c.can_edit} /></div>

      <section className="mt-10">
        <h2 className="mb-2 text-[20px] font-semibold">Projects</h2>
        {!projects.data ? <Skeleton className="h-32" /> : projects.data.results.length === 0 ? <EmptyState title="No projects you can see" /> : (
          <Table hide={{ sm: [4], md: [3, 5] }}>
            <thead><tr><Th icon={<TextTIcon />}>Project</Th><Th icon={<CircleHalfIcon />}>Status</Th><Th icon={<PercentIcon />}>Progress</Th><Th icon={<ClockIcon />} align="right">Hours</Th><Th icon={<CalendarIcon />}>Due</Th></tr></thead>
            <tbody>
              {projects.data.results.map((p) => {
                const pct = p.task_total ? (p.task_done / p.task_total) * 100 : 0;
                return (
                  <Tr key={p.id} onClick={() => router.push(`/projects/${p.id}`)}>
                    <Td><span className="flex items-center gap-2 font-medium whitespace-nowrap">{p.name}</span></Td>
                    <Td><Badge tone={PROJECT_STATUS[p.status].tone}>{PROJECT_STATUS[p.status].label}</Badge></Td>
                    <Td><div className="flex w-28 items-center gap-2"><Progress value={pct} /><span className="text-[12px] text-muted tabular">{Math.round(pct)}%</span></div></Td>
                    <Td align="right">{fmtHours(p.logged_minutes)}</Td>
                    <Td className="whitespace-nowrap">{fmtShortDate(p.due_date)}</Td>
                  </Tr>
                );
              })}
            </tbody>
          </Table>
        )}
      </section>
      <ClientCommercials client={c} />
      {c.can_edit && <ClientFormDialog open={editing} onOpenChange={setEditing} client={c} />}
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title={`Delete ${c.name}?`} description="Clients with projects can't be deleted — mark them as churned instead."
        confirmLabel="Delete" danger loading={del.isPending} onConfirm={() => del.mutate()} />
    </div>
  );
}
