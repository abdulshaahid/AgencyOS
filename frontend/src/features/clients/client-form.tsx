"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { usePeoplePicker, useOnChange } from "@/lib/hooks";
import { CLIENT_STATUS } from "@/lib/meta";
import { hasPermission, useMe } from "@/lib/session";
import type { Client, ClientStatus } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { STATES } from "@/features/finance/dialogs";

export function ClientFormDialog({ open, onOpenChange, client }: { open: boolean; onOpenChange: (o: boolean) => void; client?: Client }) {
  const me = useMe();
  const qc = useQueryClient();
  const managers = usePeoplePicker("clients.edit");
  const blank = { name: "", industry: "", status: "ACTIVE" as ClientStatus, contact_name: "", contact_email: "", contact_phone: "", website: "", address: "", gstin: "", pan: "", state_code: "", notes: "", monthly_retainer: "0", account_manager_id: String(me.id) };
  const [f, setF] = useState(blank);
  const [errors, setErrors] = useState<Record<string, string>>({});
  useOnChange(open ? `c:${client?.id ?? "new"}` : null, () => {
    setErrors({});
    setF(client ? {
      name: client.name, industry: client.industry, status: client.status, contact_name: client.contact_name, contact_email: client.contact_email,
      contact_phone: client.contact_phone, website: client.website, address: client.address, gstin: client.gstin ?? "", pan: client.pan ?? "", state_code: client.state_code ?? "", notes: client.notes, monthly_retainer: client.monthly_retainer,
      account_manager_id: client.account_manager ? String(client.account_manager.id) : "",
    } : blank);
  });
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, account_manager_id: f.account_manager_id ? Number(f.account_manager_id) : null };
      return client ? api.patch<Client>(`/clients/${client.id}`, body) : api.post<Client>("/clients", body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success(client ? "Client updated" : "Client added"); qc.invalidateQueries({ queryKey: ["clients"] }); qc.invalidateQueries({ queryKey: ["client"] }); onOpenChange(false); },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([k, v]) => [k, v[0]]))),
  });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) => setF((s) => ({ ...s, [k]: e.target.value }));
  return (
    <Dialog open={open} onOpenChange={onOpenChange} title={client ? `Edit ${client.name}` : "New client"} size="lg"
      footer={<><Button variant="ghost" onClick={() => onOpenChange(false)}>Cancel</Button><Button variant="primary" type="submit" form="client-form" loading={save.isPending}>Save</Button></>}>
      <form id="client-form" className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Field label="Company name" required error={errors.name} className="sm:col-span-2"><Input value={f.name} onChange={set("name")} autoFocus /></Field>
        <Field label="Industry" error={errors.industry}><Input value={f.industry} onChange={set("industry")} placeholder="E-commerce" /></Field>
        <Field label="Status"><Select value={f.status} onChange={set("status")}>{(Object.keys(CLIENT_STATUS) as ClientStatus[]).map((s) => <option key={s} value={s}>{CLIENT_STATUS[s].label}</option>)}</Select></Field>
        <Field label="Contact person" error={errors.contact_name}><Input value={f.contact_name} onChange={set("contact_name")} /></Field>
        <Field label="Contact email" error={errors.contact_email}><Input type="email" value={f.contact_email} onChange={set("contact_email")} /></Field>
        <Field label="Contact phone" error={errors.contact_phone}><Input value={f.contact_phone} onChange={set("contact_phone")} /></Field>
        <Field label="Website" error={errors.website}><Input value={f.website} onChange={set("website")} placeholder="https://" /></Field>
        <Field label="Monthly retainer (₹)" error={errors.monthly_retainer}><Input inputMode="decimal" value={f.monthly_retainer} onChange={set("monthly_retainer")} /></Field>
        <Field label="Account manager" error={errors.account_manager_id} hint={!hasPermission(me, "clients.assign") ? "You own the clients you add" : undefined}>
          <Select value={f.account_manager_id} onChange={set("account_manager_id")} disabled={!hasPermission(me, "clients.assign")}>
            <option value="">Unassigned</option>{managers.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}
          </Select>
        </Field>
        <Field label="Address" className="sm:col-span-2"><Textarea value={f.address} onChange={set("address")} rows={2} /></Field>
        <Field label="GSTIN" error={errors.gstin} hint="Leave blank for an unregistered customer"><Input value={f.gstin} onChange={set("gstin")} placeholder="32ABCDE1234F1Z5" className="uppercase" /></Field>
        <Field label="PAN" error={errors.pan}><Input value={f.pan} onChange={set("pan")} className="uppercase" /></Field>
        <Field label="State (place of supply)" error={errors.state_code} hint="Taken from the GSTIN when blank"><Select value={f.state_code} onChange={set("state_code")}><option value="">—</option>{Object.entries(STATES).map(([k, v]) => <option key={k} value={k}>{k} · {v}</option>)}</Select></Field>
        <Field label="Internal notes" className="sm:col-span-2"><Textarea value={f.notes} onChange={set("notes")} rows={3} /></Field>
      </form>
    </Dialog>
  );
}
