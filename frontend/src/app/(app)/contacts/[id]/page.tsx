"use client";

import { use, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  AddressBookIcon, BriefcaseIcon, BuildingsIcon, CalendarIcon, ChatCircleTextIcon, EnvelopeIcon, GraduationCapIcon, MapPinIcon, PencilSimpleIcon, PhoneIcon, PlusIcon, UserIcon, WhatsappLogoIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { ACTIVITY_KIND, ENROLMENT_STATUS, OUTCOME, type Activity, type Contact, type LeadRow } from "@/lib/crm";
import { fmtDate, fmtRelative } from "@/lib/format";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { EmptyState, Prop, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { LeadStatusBadge, Money, StageBadge } from "@/features/crm/bits";
import { CONTACT_KIND, ContactFormDialog } from "@/features/crm/contact-form";
import { LeadFormDialog } from "@/features/crm/lead-form";

interface History {
  leads: LeadRow[]; activities: Activity[]; accounts: { id: number; name: string }[];
  students: { id: number; code: string; academy: string; status: string; enrolments: { id: number; course: string; status: string; batch: string | null; net_fee: string | null; balance: string | null }[] }[];
}

export default function ContactPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  return <RequireCapability cap="view_contacts"><ContactView id={Number(id)} /></RequireCapability>;
}

function ContactView({ id }: { id: number }) {
  const contact = useQuery({ queryKey: ["contact", id], queryFn: () => api.get<Contact>(`/crm/contacts/${id}`) });
  const history = useQuery({ queryKey: ["contact", id, "history"], queryFn: () => api.get<History>(`/crm/contacts/${id}/history`) });
  const [editing, setEditing] = useState(false);
  const [newLead, setNewLead] = useState(false);

  if (contact.isError) return <EmptyState icon={<AddressBookIcon />} title="Contact not found" description="It may have been removed, or it belongs to a division you can't see." />;
  const c = contact.data;
  if (!c) return <Skeleton className="h-96" />;
  const h = history.data;
  const digits = (c.whatsapp || c.phone).replace(/\D/g, "");

  return (
    <div>
      <Crumb label={c.name} />
      <header className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
        <div className="min-w-0">
          <AddressBookIcon className="mb-4 size-[52px] text-muted max-sm:size-10" />
          <h1 className="text-[32px] leading-[1.2] font-bold sm:text-[40px]">{c.name}</h1>
        </div>
        <div className="flex gap-1">
          <Button size="sm" variant="ghost" onClick={() => setNewLead(true)}><PlusIcon /> New lead</Button>
          {c.can_edit && <Button size="sm" variant="ghost" onClick={() => setEditing(true)}><PencilSimpleIcon /> Edit</Button>}
        </div>
      </header>

      <div className="mt-6 grid gap-10 xl:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="-ml-1.5 flex flex-col">
          <Prop icon={<PhoneIcon />} label="Phone">{c.phone ? <span className="flex items-center gap-2"><a href={`tel:${c.phone}`} className="underline decoration-[var(--border-strong)] underline-offset-2">{c.phone}</a>{digits && <a href={`https://wa.me/${digits}`} target="_blank" rel="noreferrer" aria-label="WhatsApp" className="text-muted hover:text-foreground"><WhatsappLogoIcon className="size-4" /></a>}</span> : <span className="text-subtle">Empty</span>}</Prop>
          <Prop icon={<EnvelopeIcon />} label="Email">{c.email ? <a href={`mailto:${c.email}`} className="truncate underline decoration-[var(--border-strong)] underline-offset-2">{c.email}</a> : <span className="text-subtle">Empty</span>}</Prop>
          {c.company && <Prop icon={<BuildingsIcon />} label="Company">{c.company}</Prop>}
          {c.occupation && <Prop icon={<BriefcaseIcon />} label="Occupation">{c.occupation}</Prop>}
          {(c.city || c.state) && <Prop icon={<MapPinIcon />} label="Location">{[c.city, c.state].filter(Boolean).join(", ")}</Prop>}
          {c.account && <Prop icon={<BuildingsIcon />} label="Customer"><Link href={`/clients/${c.account.id}`} className="underline decoration-[var(--border-strong)] underline-offset-2">{c.account.name}</Link></Prop>}
          <Prop icon={<UserIcon />} label="Owner">{c.owner ? <span className="flex items-center gap-1.5"><Avatar user={c.owner} size="xs" />{c.owner.full_name}</span> : <span className="text-subtle">Nobody</span>}</Prop>
          <Prop icon={<ChatCircleTextIcon />} label="Marketing">{c.marketing_consent ? `Agreed ${c.consent_at ? fmtDate(c.consent_at, "d MMM yyyy") : ""}` : <span className="text-subtle">No consent</span>}</Prop>
          <Prop icon={<CalendarIcon />} label="Added">{fmtDate(c.created_at, "d MMM yyyy")}</Prop>
          {c.notes && <Callout className="mt-4" icon={<ChatCircleTextIcon />}><p className="whitespace-pre-wrap">{c.notes}</p></Callout>}

          <h2 className="mt-8 mb-2 px-1.5 text-[16px] font-semibold">Relationships</h2>
          <ul className="flex flex-col">
            {c.relationships.map((r) => (
              <li key={r.id} className="flex items-center gap-2 px-1.5 py-1.5 text-[14px]">
                <Badge tone={r.is_active ? "blue" : "neutral"}>{CONTACT_KIND[r.kind] ?? r.kind}</Badge>
                <span>{[r.department?.name, r.business_unit?.name].filter(Boolean).join(" › ")}</span>
                <span className="ml-auto text-[12px] text-muted">since {fmtDate(r.since, "MMM yyyy")}</span>
              </li>
            ))}
          </ul>
        </div>

        <div className="flex flex-col gap-8">
          <section>
            <h2 className="mb-2 text-[16px] font-semibold">Leads</h2>
            {!h ? <Skeleton className="h-24" /> : !h.leads.length ? <p className="text-[14px] text-subtle">No leads you can see.</p> : (
              <Table>
                <thead><tr><Th>Lead</Th><Th>Stage</Th><Th>Division</Th><Th>Owner</Th></tr></thead>
                <tbody>
                  {h.leads.map((l) => (
                    <Tr key={l.id}>
                      <Td><Link href={`/leads/${l.id}`} className="font-medium hover:underline">{l.interest || l.name}</Link><span className="ml-1.5 font-mono text-[12px] text-muted">{l.code}</span></Td>
                      <Td><span className="flex items-center gap-1.5"><StageBadge stage={l.stage} />{(l.status === "WON" || l.status === "LOST") && <LeadStatusBadge status={l.status} />}</span></Td>
                      <Td className="text-muted">{l.business_unit?.code || l.department?.code}</Td>
                      <Td className="text-muted">{l.owner?.full_name ?? "—"}</Td>
                    </Tr>
                  ))}
                </tbody>
              </Table>
            )}
          </section>

          {h && h.students.length > 0 && (
            <section>
              <h2 className="mb-2 text-[16px] font-semibold">Academy</h2>
              {h.students.map((s) => (
                <div key={s.id} className="mb-3">
                  <Link href={`/academy/students/${s.id}`} className="flex items-center gap-2 text-[14px] font-medium hover:underline"><GraduationCapIcon className="size-4 text-muted" />{s.academy} <span className="font-mono text-[12px] font-normal text-muted">{s.code}</span></Link>
                  <ul className="mt-1 ml-6 flex flex-col gap-1 text-[14px]">
                    {s.enrolments.map((e) => (
                      <li key={e.id} className="flex flex-wrap items-center gap-2">
                        <span>{e.course}</span>{e.batch && <span className="text-muted">· {e.batch}</span>}
                        <Badge tone={ENROLMENT_STATUS[e.status]?.tone ?? "neutral"}>{ENROLMENT_STATUS[e.status]?.label ?? e.status}</Badge>
                        {e.balance !== null && Number(e.balance) > 0 && <span className="text-warning">Due <Money value={e.balance} /></span>}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </section>
          )}

          <section>
            <h2 className="mb-2 text-[16px] font-semibold">Activity</h2>
            {!h ? <Skeleton className="h-24" /> : !h.activities.length ? <p className="text-[14px] text-subtle">Nothing logged yet.</p> : (
              <ul className="flex flex-col">
                {h.activities.map((a) => (
                  <li key={a.id} className="flex gap-3 border-b border-border py-2.5 text-[14px] last:border-0">
                    <span className="w-20 shrink-0 text-[12px] text-muted">{ACTIVITY_KIND[a.kind]}</span>
                    <div className="min-w-0 flex-1">
                      <p className="truncate">{a.subject}{a.outcome && <span className="ml-1.5 text-muted">· {OUTCOME[a.outcome] ?? a.outcome}</span>}</p>
                      {a.body && <p className="line-clamp-2 text-[13px] text-muted">{a.body}</p>}
                      <p className="text-[12px] text-subtle">{a.owner?.full_name}{a.lead && <> · <Link href={`/leads/${a.lead.id}`} className="hover:underline">{a.lead.code}</Link></>} · {fmtRelative(a.completed_at ?? a.due_at ?? a.created_at)}{a.status === "PLANNED" && " (planned)"}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
      <ContactFormDialog open={editing} onOpenChange={setEditing} contact={c} />
      <LeadFormDialog open={newLead} onOpenChange={setNewLead} defaults={{ name: c.name, phone: c.phone, email: c.email, company: c.company, city: c.city }} />
    </div>
  );
}
