"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowCounterClockwiseIcon, LockIcon, ShieldCheckIcon, UsersIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useOnChange } from "@/lib/hooks";
import { roleTone } from "@/lib/meta";
import { useMe } from "@/lib/session";
import type { Catalogue, RoleDetail, ScopeName } from "@/lib/types";
import { Crumb } from "@/components/shell/crumb";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/card";
import { Select, Switch } from "@/components/ui/input";
import { EmptyState, Skeleton, Tabs } from "@/components/ui/misc";
import { Section } from "@/features/settings/section";

type Member = { user: { id: number; full_name: string; initials: string; email: string; job_title: string; is_active: boolean };
  department: string | null; business_unit: string | null; team: string | null };

export default function RoleEditorPage() {
  return <RequireCapability cap="view_roles"><RoleEditor /></RequireCapability>;
}

function RoleEditor() {
  const { id } = useParams<{ id: string }>();
  const me = useMe();
  const qc = useQueryClient();
  const role = useQuery({ queryKey: ["role", id], queryFn: () => api.get<RoleDetail>(`/roles/${id}`) });
  const cat = useQuery({ queryKey: ["rbac-catalogue"], queryFn: () => api.get<Catalogue>("/rbac/catalogue"), staleTime: Infinity });
  const members = useQuery({ queryKey: ["role", id, "members"], queryFn: () => api.get<Member[]>(`/roles/${id}/members`) });
  const [tab, setTab] = useState("permissions");
  const [grants, setGrants] = useState<Record<string, ScopeName | "">>({});
  const [fields, setFields] = useState<Record<string, "view" | "edit" | "">>({});
  useOnChange(role.data?.updated_at, () => { setGrants(role.data?.grants ?? {}); setFields(role.data?.fields_access ?? {}); });
  const holds = !!members.data?.some((m) => m.user.id === me.id);
  const editable = me.capabilities.manage_roles && !holds;

  const dirty = useMemo(() => {
    if (!role.data) return false;
    const a = role.data.grants, b = role.data.fields_access;
    return Object.keys({ ...a, ...grants }).some((k) => (a[k] ?? "") !== (grants[k] ?? ""))
      || Object.keys({ ...b, ...fields }).some((k) => (b[k] ?? "") !== (fields[k] ?? ""));
  }, [role.data, grants, fields]);

  const save = useMutation({
    mutationFn: () => {
      const g: Record<string, string | null> = {};
      for (const k of new Set([...Object.keys(role.data!.grants), ...Object.keys(grants)])) if ((role.data!.grants[k] ?? "") !== (grants[k] ?? "")) g[k] = grants[k] || null;
      const fl: Record<string, string | null> = {};
      for (const k of new Set([...Object.keys(role.data!.fields_access), ...Object.keys(fields)])) if ((role.data!.fields_access[k] ?? "") !== (fields[k] ?? "")) fl[k] = fields[k] || null;
      return api.put<RoleDetail>(`/roles/${id}/grants`, { grants: g, fields: fl });
    },
    onSuccess: (d) => { qc.setQueryData(["role", id], d); qc.invalidateQueries({ queryKey: ["roles"] }); qc.invalidateQueries({ queryKey: ["me"] }); toast.success("Permissions saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const archive = useMutation({
    mutationFn: () => api.patch(`/roles/${id}`, { is_active: !role.data!.is_active }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["role", id] }); qc.invalidateQueries({ queryKey: ["roles"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (role.isError) return <EmptyState title="Role not found" />;
  if (!role.data || !cat.data) return <Skeleton className="h-96" />;
  const r = role.data;
  const groups = Array.from(new Set(cat.data.modules.map((m) => m.group)));
  const fieldCats = Array.from(new Set(cat.data.fields.map((f) => f.category_label)));

  return (
    <div className="flex flex-col gap-6">
      <Crumb label={r.name} />
      <div className="flex flex-wrap items-center gap-2">
        <Link href="/settings/roles" className="text-[14px] text-muted hover:underline">Roles</Link><span className="text-subtle">/</span>
        <Badge tone={roleTone(r.code)}>{r.name}</Badge>
        <span className="text-[13px] text-muted">{r.level_label}</span>
        {r.is_system && <span className="flex items-center gap-1 text-[13px] text-muted"><LockIcon className="size-3.5" /> Built-in</span>}
        {r.is_privileged && <span className="flex items-center gap-1 text-[13px] text-muted"><ShieldCheckIcon className="size-3.5" /> Requires MFA</span>}
        <div className="ml-auto flex gap-1">
          {editable && dirty && <Button size="sm" variant="ghost" onClick={() => { setGrants(r.grants); setFields(r.fields_access); }}><ArrowCounterClockwiseIcon /> Discard</Button>}
          {editable && <Button size="sm" variant="primary" disabled={!dirty} loading={save.isPending} onClick={() => save.mutate()}>Save changes</Button>}
          {me.capabilities.manage_roles && !r.is_system && <Button size="sm" variant="ghost" onClick={() => archive.mutate()}>{r.is_active ? "Archive" : "Restore"}</Button>}
        </div>
      </div>
      {r.description && <p className="-mt-3 text-[14px] text-muted">{r.description}</p>}
      {holds && me.capabilities.manage_roles && <Callout icon={<LockIcon />}>You hold this role, so you can&apos;t change it. Ask another administrator.</Callout>}

      <Tabs value={tab} onValueChange={setTab} items={[
        { value: "permissions", label: "Permissions" }, { value: "fields", label: "Sensitive fields" },
        { value: "members", label: "People", count: members.data?.length },
      ]} />

      {tab === "permissions" && groups.map((g) => (
        <Section key={g} title={g}>
          <div className="overflow-x-auto">
            <table className="w-full text-[14px]">
              <tbody>
                {cat.data.modules.filter((m) => m.group === g).map((m) => (
                  <tr key={m.key} className="border-b border-[var(--border)] last:border-0 align-top">
                    <td className="w-56 py-2 pr-4">
                      <p className="font-medium">{m.label}</p>
                      {m.stage > 0 && <p className="text-[12px] text-subtle">Arrives in stage {m.stage}</p>}
                    </td>
                    <td className="py-1.5">
                      <div className="flex flex-wrap gap-x-4 gap-y-1.5">
                        {m.actions.map((a) => {
                          const code = `${m.key}.${a.key}`;
                          const v = grants[code] ?? "";
                          return (
                            <label key={a.key} className="flex items-center gap-1.5">
                              <span className={v ? "text-foreground" : "text-muted"}>{a.label}</span>
                              {a.scoped ? (
                                <Select aria-label={`${m.label}: ${a.label}`} value={v} disabled={!editable}
                                  onChange={(e) => setGrants({ ...grants, [code]: e.target.value as ScopeName | "" })}
                                  className="h-7 w-auto py-0 text-[13px]">
                                  <option value="">—</option>
                                  {cat.data.scopes.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                                </Select>
                              ) : (
                                <Switch checked={!!v} disabled={!editable} onCheckedChange={(on) => setGrants({ ...grants, [code]: on ? "all" : "" })} label={`${m.label}: ${a.label}`} />
                              )}
                            </label>
                          );
                        })}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      ))}

      {tab === "fields" && fieldCats.map((c) => (
        <Section key={c} title={c} description="Hidden from people without access; edits need edit access.">
          <div className="rows">
            {cat.data.fields.filter((f) => f.category_label === c).map((f) => (
              <div key={f.key} className="flex min-h-[37px] items-center gap-3 px-1 py-1 text-[14px]">
                <span className="min-w-0 flex-1 truncate">{f.label} <span className="font-mono text-[12px] text-subtle">{f.key}</span></span>
                <Select aria-label={f.label} value={fields[f.key] ?? ""} disabled={!editable} onChange={(e) => setFields({ ...fields, [f.key]: e.target.value as "view" | "edit" | "" })} className="h-7 w-32 py-0 text-[13px]">
                  <option value="">Hidden</option><option value="view">Can view</option><option value="edit">Can edit</option>
                </Select>
              </div>
            ))}
          </div>
        </Section>
      ))}

      {tab === "members" && (
        !members.data ? <Skeleton className="h-40" /> : members.data.length === 0 ? <EmptyState icon={<UsersIcon />} title="Nobody has this role" description="Assign it from a person's Access tab." /> : (
          <div className="rows">
            {members.data.map((m) => (
              <Link key={`${m.user.id}-${m.department}-${m.business_unit}-${m.team}`} href={`/people/${m.user.id}`} className="flex min-h-[40px] items-center gap-2.5 px-1 py-1.5 text-[14px] hover-fill">
                <Avatar user={m.user} size="sm" />
                <span className="min-w-0 flex-1 truncate">{m.user.full_name} <span className="text-[12px] text-muted">{m.user.job_title}</span></span>
                <span className="text-[12px] text-muted">{[m.department, m.business_unit, m.team].filter(Boolean).join(" · ") || "Own department"}</span>
              </Link>
            ))}
          </div>
        )
      )}
    </div>
  );
}
