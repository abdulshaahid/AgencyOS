"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { UserListIcon } from "@phosphor-icons/react";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { useDebounced, useDepartments } from "@/lib/hooks";
import { EMPLOYEE_STATUS, type Employee } from "@/lib/hr";
import type { Paginated } from "@/lib/types";
import { RequireCapability } from "@/components/shell/guard";
import { Badge } from "@/components/ui/badge";
import { EmptyState, FilterSelect, PageHeader, SearchInput, Skeleton, ViewBar } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { HrTabs, useShifts } from "@/features/hr/ui";

export default function HrPage() {
  return <RequireCapability cap="view_hr"><People /></RequireCapability>;
}

function People() {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [dept, setDept] = useState("");
  const [shift, setShift] = useState("");
  const q = useDebounced(search);
  const depts = useDepartments();
  const shifts = useShifts();
  const list = useQuery({
    queryKey: ["hr-employees", q, status, dept, shift],
    queryFn: () => api.get<Paginated<Employee>>("/hr/employees", { search: q || undefined, status: status || undefined, department: dept || undefined, shift: shift || undefined, page_size: 200 }),
  });
  const rows = list.data?.results ?? [];
  return (
    <div>
      <PageHeader icon={<UserListIcon />} title="HR" description="Employment records, probation, statutory IDs and salary accounts.">
        <HrTabs />
      </PageHeader>
      <ViewBar className="mb-3">
        <SearchInput value={search} onChange={setSearch} placeholder="Search name, email or code" />
        <FilterSelect label="Status" value={status} onChange={setStatus}>
          <option value="">Current staff</option>
          {Object.entries(EMPLOYEE_STATUS).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
        </FilterSelect>
        <FilterSelect label="Department" value={dept} onChange={setDept}>
          <option value="">Any department</option>{(depts.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
        </FilterSelect>
        <FilterSelect label="Shift" value={shift} onChange={setShift}>
          <option value="">Any shift</option>{(shifts.data ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </FilterSelect>
      </ViewBar>
      {list.isError ? <EmptyState title="Couldn't load people" description={errorMessage(list.error)} /> : !list.data ? <Skeleton className="h-64" /> : rows.length === 0 ? (
        <EmptyState icon={<UserListIcon />} title="Nobody here" description="Try another filter." />
      ) : (
        <Table hide={{ sm: [2, 3, 4] }}>
          <thead><tr><Th>Name</Th><Th>Status</Th><Th>Department</Th><Th>Joined</Th><Th>Shift</Th></tr></thead>
          <tbody>
            {rows.map((e) => (
              <Tr key={e.id} onClick={() => router.push(`/hr/${e.person.id}`)}>
                <Td className="font-medium">{e.person.name}<div className="text-[12px] font-normal text-subtle">{[e.person.employee_code, e.person.job_title].filter(Boolean).join(" · ")}</div></Td>
                <Td>
                  <Badge tone={EMPLOYEE_STATUS[e.status].tone}>{EMPLOYEE_STATUS[e.status].label}</Badge>
                  {e.status === "PROBATION" && e.probation_end && <div className="mt-0.5 text-[12px] text-subtle">until {fmtDate(e.probation_end, "d MMM")}</div>}
                  {e.status === "NOTICE" && e.last_working_day && <div className="mt-0.5 text-[12px] text-subtle">last day {fmtDate(e.last_working_day, "d MMM")}</div>}
                </Td>
                <Td className="text-muted">{e.person.department ?? "—"}</Td>
                <Td className="text-muted">{e.joined_on ? fmtDate(e.joined_on, "d MMM yyyy") : "—"}</Td>
                <Td className="text-muted">{e.shift?.name ?? "Default"}</Td>
              </Tr>
            ))}
          </tbody>
        </Table>
      )}
    </div>
  );
}
