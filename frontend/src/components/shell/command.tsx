"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Command } from "cmdk";
import { Dialog as D } from "radix-ui";
import { BriefcaseIcon, CheckSquareIcon, FolderSimpleIcon, MagnifyingGlassIcon, UserIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import { useDebounced } from "@/lib/hooks";
import { useMe } from "@/lib/session";
import { itemForPath, navFor } from "./nav";

interface Result { type: "project" | "task" | "client" | "person"; id: number; title: string; subtitle: string; href: string }
const ICONS = { project: FolderSimpleIcon, task: CheckSquareIcon, client: BriefcaseIcon, person: UserIcon };
const GROUPS: Record<Result["type"], string> = { task: "Tasks", project: "Projects", client: "Clients", person: "People" };

export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (o: boolean) => void }) {
  const router = useRouter();
  const me = useMe();
  const [q, setQ] = useState("");
  const dq = useDebounced(q.trim(), 200);
  const { data, isFetching } = useQuery({
    queryKey: ["search", dq],
    queryFn: () => api.get<{ results: Result[] }>("/search", { q: dq }),
    enabled: open && dq.length >= 2,
    staleTime: 15_000,
  });

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  const go = (href: string) => {
    onOpenChange(false);
    setQ("");
    router.push(href);
  };

  const results = data?.results ?? [];
  const grouped = (Object.keys(GROUPS) as Result["type"][])
    .map((t) => ({ type: t, items: results.filter((r) => r.type === t) }))
    .filter((g) => g.items.length);
  const itemCls = "flex h-9 cursor-pointer items-center gap-2.5 rounded-md px-2 text-[14px] data-[selected=true]:bg-hover";
  const groupCls = "px-2 pb-1 [&_[cmdk-group-heading]]:flex [&_[cmdk-group-heading]]:h-8 [&_[cmdk-group-heading]]:items-center [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:text-[12px] [&_[cmdk-group-heading]]:font-medium [&_[cmdk-group-heading]]:text-subtle";
  const pages = [{ section: "Go to", items: [itemForPath("/dashboard")!] }, ...navFor(me), { section: "Account", items: [itemForPath("/settings")!] }];

  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      <D.Portal>
        <D.Overlay className="fixed inset-0 z-50 bg-[var(--overlay)] animate-fade" />
        <D.Content className="fixed top-[12vh] left-1/2 z-50 w-[calc(100vw-2rem)] max-w-[755px] -translate-x-1/2 overflow-hidden rounded-xl bg-elevated shadow-pop animate-dialog focus:outline-none">
          <D.Title className="sr-only">Search</D.Title>
          <D.Description className="sr-only">Search projects, tasks, clients and people</D.Description>
          <Command shouldFilter={false} loop>
            <div className="flex items-center gap-2.5 px-4 shadow-[inset_0_-1px_0_var(--border)]">
              <MagnifyingGlassIcon className="size-[18px] text-subtle" />
              <Command.Input
                value={q}
                onValueChange={setQ}
                placeholder="Search or jump to…"
                className="h-12 flex-1 bg-transparent text-[16px] outline-none placeholder:text-subtle"
              />
              {isFetching && <span className="text-xs text-subtle">Searching…</span>}
            </div>
            <Command.List className="max-h-[50vh] overflow-y-auto py-2 scrollbar-thin">
              {dq.length >= 2 && !isFetching && results.length === 0 && (
                <Command.Empty className="px-4 py-10 text-center text-[14px] text-subtle">No results</Command.Empty>
              )}
              {grouped.map((g) => (
                <Command.Group key={g.type} heading={GROUPS[g.type]} className={groupCls}>
                  {g.items.map((r) => {
                    const Icon = ICONS[r.type];
                    return (
                      <Command.Item key={`${r.type}-${r.id}`} value={`${r.type}-${r.id}`} onSelect={() => go(r.href)} className={itemCls}>
                        <Icon className="size-[18px] shrink-0 text-subtle" />
                        <span className="truncate">{r.title}</span>
                        <span className="ml-auto truncate text-[12px] text-subtle">{r.subtitle}</span>
                      </Command.Item>
                    );
                  })}
                </Command.Group>
              ))}
              {dq.length < 2 &&
                pages.map((s) => (
                  <Command.Group key={s.section} heading={s.section} className={groupCls}>
                    {s.items.map((it) => (
                      <Command.Item key={it.href} value={it.href} onSelect={() => go(it.href)} className={itemCls}>
                        <it.icon className="size-[18px] shrink-0 text-subtle" /> {it.label}
                      </Command.Item>
                    ))}
                  </Command.Group>
                ))}
            </Command.List>
          </Command>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
