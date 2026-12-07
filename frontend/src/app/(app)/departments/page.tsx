"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { BuildingsIcon, DotsThreeIcon, PencilSimpleIcon, PlusIcon, TrashIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import { useDepartments, usePeoplePicker } from "@/lib/hooks";
import { useMe } from "@/lib/session";
import type { Department } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Select, Textarea } from "@/components/ui/input";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/menu";
import { ConfirmDialog, EmptyState, PageHeader, Skeleton } from "@/components/ui/misc";

export default function DepartmentsPage() {
  const me = useMe();
  const qc = useQueryClient();
  const depts = useDepartments();
  const [editing, setEditing] = useState<Department | "new" | null>(null);
  const [deleting, setDeleting] = useState<Department | null>(null);
  const canManage = me.capabilities.manage_departments;
  const del = useMutation({
    mutationFn: (id: number) => api.del(`/departments/${id}`),
    onSuccess: () => { toast.success("Department deleted"); setDeleting(null); qc.invalidateQueries({ queryKey: ["departments"] }); },
  });
  return (
    <div>
      <PageHeader icon={<BuildingsIcon />} title="Departments" description="How the agency is organised."
        actions={canManage && <Button variant="primary" size="sm" onClick={() => setEditing("new")}><PlusIcon /> New</Button>} />
      {!depts.data ? <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-40 rounded-xl" />)}</div> :
        depts.data.length === 0 ? <div><EmptyState icon={<BuildingsIcon />} title="No departments yet" /></div> : (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {depts.data.map((d) => (
              <Card key={d.id} className="group flex flex-col p-5 transition-colors duration-150 hover:bg-card-hover">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="text-[14px] font-medium">{d.name}</p>
                    <p className="text-[12px] text-subtle">{d.code}</p>
                  </div>
                  {canManage && (
                    <Menu>
                      <MenuTrigger asChild><Button variant="ghost" size="icon-sm" aria-label="Department actions" className="opacity-0 group-hover:opacity-100 data-[state=open]:opacity-100"><DotsThreeIcon /></Button></MenuTrigger>
                      <MenuContent>
                        <MenuItem onSelect={() => setEditing(d)}><PencilSimpleIcon /> Edit</MenuItem>
                        <MenuItem danger onSelect={() => setDeleting(d)}><TrashIcon /> Delete</MenuItem>
                      </MenuContent>
                    </Menu>
                  )}
                </div>
                {d.description && <p className="mt-2 line-clamp-2 text-[14px] text-muted">{d.description}</p>}
                <div className="mt-auto flex items-center justify-between pt-3 text-[14px]">
                  {d.head ? <Link href={`/people/${d.head.id}`} className="flex items-center gap-1.5 rounded-md px-1 -ml-1 hover-fill"><Avatar user={d.head} size="xs" />{d.head.full_name}</Link> : <span className="text-subtle">No head</span>}
                  <Link href={`/people?department=${d.id}`} className="text-[12px] text-muted hover:underline">{d.member_count} people · {d.project_count} projects</Link>
                </div>
              </Card>
            ))}
          </div>
        )}
      <DepartmentDialog dept={editing} onClose={() => setEditing(null)} />
      <ConfirmDialog open={!!deleting} onOpenChange={(o) => !o && setDeleting(null)} title={`Delete ${deleting?.name}?`}
        description="Only empty departments can be deleted." confirmLabel="Delete" danger loading={del.isPending} onConfirm={() => deleting && del.mutate(deleting.id)} />
    </div>
  );
}

function DepartmentDialog({ dept, onClose }: { dept: Department | "new" | null; onClose: () => void }) {
  const qc = useQueryClient();
  const people = usePeoplePicker();
  const existing = dept && dept !== "new" ? dept : null;
  const [f, setF] = useState({ name: "", code: "", description: "", head_id: "" });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [key, setKey] = useState<string | null>(null);
  const k = dept === "new" ? "new" : existing ? String(existing.id) : null;
  if (k !== key) {
    setKey(k);
    setErrors({});
    setF(existing ? { name: existing.name, code: existing.code, description: existing.description, head_id: existing.head ? String(existing.head.id) : "" } : { name: "", code: "", description: "", head_id: "" });
  }
  const save = useMutation({
    mutationFn: () => {
      const body = { ...f, head_id: f.head_id ? Number(f.head_id) : null };
      return existing ? api.patch(`/departments/${existing.id}`, body) : api.post("/departments", body);
    },
    meta: { form: true },
    onSuccess: () => { toast.success(existing ? "Department updated" : "Department created"); qc.invalidateQueries({ queryKey: ["departments"] }); onClose(); },
    onError: (e) => e instanceof ApiError && setErrors(Object.fromEntries(Object.entries(e.fieldErrors).map(([a, b]) => [a, b[0]]))),
  });
  return (
    <Dialog open={!!dept} onOpenChange={(o) => !o && onClose()} title={existing ? "Edit department" : "New department"}
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" type="submit" form="dept-form" loading={save.isPending}>Save</Button></>}>
      <form id="dept-form" className="grid gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="grid grid-cols-[1fr_110px] gap-3">
          <Field label="Name" required error={errors.name}><Input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoFocus /></Field>
          <Field label="Code" required error={errors.code}><Input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toUpperCase() })} className="font-mono" /></Field>
        </div>
        <Field label="Description"><Textarea value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} rows={2} /></Field>
        <Field label="Department head">
          <Select value={f.head_id} onChange={(e) => setF({ ...f, head_id: e.target.value })}><option value="">None</option>{people.data?.map((u) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</Select>
        </Field>
      </form>
    </Dialog>
  );
}
