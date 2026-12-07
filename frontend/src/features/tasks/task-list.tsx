"use client";

import {
  CalendarIcon, CaretDoubleUpIcon, ChatTextIcon, CircleHalfIcon, FolderSimpleIcon, TextTIcon, UserIcon,
} from "@phosphor-icons/react";
import type { Task } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { DueDate, PriorityIcon, StatusBadge } from "./bits";
import { useTaskPeek } from "./hooks";

/** Tasks as a Notion table on desktop and a list on phones. */
export function TaskTable({ tasks, showProject = true }: { tasks: Task[]; showProject?: boolean }) {
  const { open } = useTaskPeek();
  return (
    <>
      <Table className="hidden md:block" hide={{ xl: showProject ? [2, 5] : [4] }}>
        <thead>
          <tr>
            <Th className="w-[42%]" icon={<TextTIcon />}>Task</Th>
            {showProject && <Th icon={<FolderSimpleIcon />}>Project</Th>}
            <Th icon={<CircleHalfIcon />}>Status</Th>
            <Th icon={<UserIcon />}>Assignee</Th>
            <Th icon={<CaretDoubleUpIcon />}>Priority</Th>
            <Th icon={<CalendarIcon />}>Due</Th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((t) => (
            <Tr key={t.id} onClick={() => open(t.id)}>
              <Td>
                <div className="flex min-w-[240px] items-center gap-2">
                  <span className="truncate font-medium">{t.title}</span>
                  <span className="shrink-0 text-[12px] text-subtle">{t.code}</span>
                  {t.comment_count > 0 && (
                    <span className="flex shrink-0 items-center gap-0.5 text-[12px] text-subtle"><ChatTextIcon className="size-3" />{t.comment_count}</span>
                  )}
                </div>
              </Td>
              {showProject && (
                <Td>
                  <span className="whitespace-nowrap">{t.project.name}</span>
                </Td>
              )}
              <Td><StatusBadge status={t.status} /></Td>
              <Td>
                {t.assignee ? (
                  <span className="flex items-center gap-2 whitespace-nowrap"><Avatar user={t.assignee} size="xs" />{t.assignee.full_name}</span>
                ) : <span className="text-subtle">Unassigned</span>}
              </Td>
              <Td><PriorityIcon priority={t.priority} withLabel /></Td>
              <Td><DueDate date={t.due_date} done={t.status === "DONE"} /></Td>
            </Tr>
          ))}
        </tbody>
      </Table>
      <div className="flex flex-col shadow-[inset_0_1px_0_var(--border)] md:hidden">
        {tasks.map((t) => (
          <button key={t.id} type="button" onClick={() => open(t.id)} className="flex w-full items-center gap-2.5 px-1 py-2 text-left shadow-[inset_0_-1px_0_var(--border)] hover-fill">
            <span className="flex size-5 items-center justify-center"><PriorityIcon priority={t.priority} /></span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-medium">{t.title}</p>
              <div className="mt-1 flex items-center gap-2 text-[12px] text-muted">
                <StatusBadge status={t.status} />
                {showProject && <span className="truncate">{t.project.name}</span>}
              </div>
            </div>
            <div className="flex flex-col items-end gap-1 text-[12px]">
              <DueDate date={t.due_date} done={t.status === "DONE"} />
              {t.assignee && <Avatar user={t.assignee} size="xs" />}
            </div>
          </button>
        ))}
      </div>
    </>
  );
}
