"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  BuildingsIcon, CalendarIcon, EnvelopeIcon, ShieldIcon, TextTIcon, UserIcon, UserPlusIcon, UsersIcon,
} from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced, useDepartments, useRoles } from "@/lib/hooks";
import { fmtDate } from "@/lib/format";
import { roleTone } from "@/lib/meta";
import { useMe } from "@/lib/session";
import type { Paginated, User } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/input";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { UserFormDialog } from "@/features/people/user-form";

export default function PeoplePage() {
  const me = useMe();
  const router = useRouter();
  const depts = useDepartments();
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [dept, setDept] = useState("");
  const [inactive, setInactive] = useState(false);
  const [adding, setAdding] = useState(false);
  const q = useDebounced(search);
  const canManage = me.capabilities.manage_users;
  const roles = useRoles(me.capabilities.view_roles || canManage);
  const list = useQuery({
    queryKey: ["users", q, role, dept, inactive],
    queryFn: () => api.get<Paginated<User>>("/users", { search: q, role, department: dept, include_inactive: inactive ? 1 : undefined, page_size: 300 }),
  });

  return (
    <div>
      <PageHeader icon={<UsersIcon />} title="Directory" description={list.data ? `${list.data.count} people` : "Everyone you can see across the organisation"}
      >
        <ViewBar views={
          <div className="flex flex-wrap items-center gap-1">
            <FilterSelect label="Role" value={role} onChange={setRole}>
              <option value="">All roles</option>
              {roles.data?.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
            </FilterSelect>
            <FilterSelect label="Department" value={dept} onChange={setDept}>
              <option value="">All departments</option>
              {depts.data?.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </FilterSelect>
            {canManage && <label className="flex h-7 items-center gap-2 rounded-md px-2 text-[14px] text-muted hover-fill"><Checkbox checked={inactive} onChange={(e) => setInactive(e.target.checked)} /> Deactivated</label>}
          </div>
        }>
          <SearchInput value={search} onChange={setSearch} placeholder="Search people" />
          {canManage && <Button variant="primary" size="sm" onClick={() => setAdding(true)}><UserPlusIcon /> New</Button>}
        </ViewBar>
      </PageHeader>
      <div className="-mt-3">
        {!list.data ? <Skeleton className="h-60" /> : list.data.results.length === 0 ? <EmptyState icon={<UsersIcon />} title="No one matches these filters" /> : (
          <Table hide={{ md: [3, 6], xl: [4, 5] }}>
            <thead><tr><Th icon={<TextTIcon />}>Name</Th><Th icon={<ShieldIcon />}>Role</Th><Th icon={<BuildingsIcon />}>Department</Th><Th icon={<UserIcon />}>Reports to</Th><Th icon={<EnvelopeIcon />}>Email</Th><Th icon={<CalendarIcon />}>Joined</Th></tr></thead>
            <tbody>
              {list.data.results.map((u) => (
                <Tr key={u.id} onClick={() => router.push(`/people/${u.id}`)} className={u.is_active ? "" : "opacity-55"}>
                  <Td>
                    <span className="flex items-center gap-2 whitespace-nowrap">
                      <Avatar user={u} size="sm" />
                      <span className="font-medium">{u.full_name}</span>
                      {!u.is_active && <span className="text-[12px] text-muted">(deactivated)</span>}
                      <span className="hidden truncate text-[12px] text-muted 2xl:inline">{u.job_title}</span>
                    </span>
                  </Td>
                  <Td><Badge tone={roleTone(u.role)}>{u.role_name}</Badge>{u.roles.length > 1 && <span className="ml-1 text-[12px] text-subtle">+{u.roles.length - 1}</span>}</Td>
                  <Td className="whitespace-nowrap">{u.department?.name ?? <span className="text-subtle">—</span>}</Td>
                  <Td className="whitespace-nowrap">{u.manager ? <span className="flex items-center gap-1.5"><Avatar user={u.manager} size="xs" />{u.manager.full_name}</span> : <span className="text-subtle">—</span>}</Td>
                  <Td className="text-muted">{u.email}</Td>
                  <Td className="whitespace-nowrap">{fmtDate(u.joined_on, "MMM yyyy")}</Td>
                </Tr>
              ))}
            </tbody>
          </Table>
        )}
      </div>
      <UserFormDialog open={adding} onOpenChange={setAdding} />
    </div>
  );
}
