"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { TrayIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { fmtRelative } from "@/lib/format";
import type { Notification, Paginated } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/input";
import { EmptyState, PageHeader, Segmented, Skeleton, Tabs } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";

interface Pref { kind: string; label: string; in_app: boolean; email: boolean; locked: boolean }
const PAGE = 30;

export default function NotificationsPage() {
  const [tab, setTab] = useState("inbox");
  return (
    <div className="mx-auto max-w-[760px]">
      <PageHeader icon={<TrayIcon />} title="Inbox" description="Assignments, follow-ups, approvals and alerts sent to you.">
        <Tabs value={tab} onValueChange={setTab} items={[{ value: "inbox", label: "Notifications" }, { value: "prefs", label: "Delivery" }]} />
      </PageHeader>
      {tab === "inbox" ? <Inbox /> : <Preferences />}
    </div>
  );
}

function Inbox() {
  const qc = useQueryClient();
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [page, setPage] = useState(1);
  const list = useQuery({
    queryKey: ["notifications", "page", filter, page],
    queryFn: () => api.get<Paginated<Notification>>("/notifications", { unread: filter === "unread" ? 1 : undefined, page, page_size: PAGE }),
    placeholderData: (p) => p,
  });
  const readAll = useMutation({ mutationFn: () => api.post("/notifications/read-all"), onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }) });
  const readOne = useMutation({ mutationFn: (id: number) => api.post(`/notifications/${id}/read`), onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }), meta: { silent: true } });
  const rows = list.data?.results ?? [];
  const count = list.data?.count ?? 0;

  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <Segmented value={filter} onChange={(v) => { setFilter(v); setPage(1); }} options={[{ value: "all", label: "All" }, { value: "unread", label: "Unread" }]} />
        <Button variant="ghost" size="sm" onClick={() => readAll.mutate()}>Mark all as read</Button>
      </div>
      {!list.data ? <Skeleton className="h-80" /> : !rows.length ? (
        <EmptyState icon={<TrayIcon />} title="You're all caught up" />
      ) : (
        <ul className="flex flex-col">
          {rows.map((n) => (
            <li key={n.id}>
              <Link href={n.link || "#"} onClick={() => !n.is_read && readOne.mutate(n.id)} className="flex gap-3 rounded-md px-2 py-2.5 transition-colors duration-[20ms] hover:bg-hover">
                <Avatar user={n.actor} size="md" />
                <div className="min-w-0 flex-1">
                  <p className={cn("text-[14px] leading-snug", n.is_read ? "text-muted" : "font-medium")}>{n.title}</p>
                  {n.body && <p className="mt-0.5 line-clamp-2 text-[13px] text-muted">{n.body}</p>}
                  <p className="mt-0.5 text-[12px] text-subtle">{fmtRelative(n.created_at)}</p>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {count > PAGE && (
        <div className="mt-3 flex items-center justify-end gap-2 text-[13px] text-muted">
          <Button size="sm" variant="ghost" disabled={page === 1} onClick={() => setPage(page - 1)}>Newer</Button>
          <Button size="sm" variant="ghost" disabled={page * PAGE >= count} onClick={() => setPage(page + 1)}>Older</Button>
        </div>
      )}
    </div>
  );
}

function Preferences() {
  const qc = useQueryClient();
  const prefs = useQuery({ queryKey: ["notification-prefs"], queryFn: () => api.get<Pref[]>("/notifications/preferences") });
  const save = useMutation({
    mutationFn: (rows: Pref[]) => api.put<Pref[]>("/notifications/preferences", rows),
    onSuccess: (rows) => { qc.setQueryData(["notification-prefs"], rows); toast.success("Saved"); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!prefs.data) return <Skeleton className="h-80" />;
  const set = (kind: string, patch: Partial<Pref>) => save.mutate(prefs.data!.map((p) => (p.kind === kind ? { ...p, ...patch } : p)));
  return (
    <div>
      <p className="mb-3 text-[14px] text-muted">Choose where each kind of notification reaches you. Security alerts always arrive both ways.</p>
      <Table>
        <thead><tr><Th>Kind</Th><Th align="center">In the app</Th><Th align="center">Email</Th></tr></thead>
        <tbody>
          {prefs.data.map((p) => (
            <Tr key={p.kind}>
              <Td>{p.label}</Td>
              <Td align="center"><Switch checked={p.in_app} disabled={p.locked || save.isPending} onCheckedChange={(v) => set(p.kind, { in_app: v })} label={`${p.label} in the app`} /></Td>
              <Td align="center"><Switch checked={p.email} disabled={p.locked || save.isPending} onCheckedChange={(v) => set(p.kind, { email: v })} label={`${p.label} by email`} /></Td>
            </Tr>
          ))}
        </tbody>
      </Table>
    </div>
  );
}
