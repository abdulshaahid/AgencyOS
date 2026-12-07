"use client";

import { useMemo, useState } from "react";
import {
  DndContext, DragOverlay, PointerSensor, KeyboardSensor, closestCorners, useDroppable, useSensor, useSensors,
  type DragEndEvent, type DragOverEvent, type DragStartEvent,
} from "@dnd-kit/core";
import { SortableContext, arrayMove, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ChatTextIcon, ListChecksIcon, PlusIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api } from "@/lib/api";
import { cn } from "@/lib/cn";
import { TASK_STATUS, TASK_STATUS_ORDER } from "@/lib/meta";
import { useMe } from "@/lib/session";
import type { Task, TaskStatus } from "@/lib/types";
import { Avatar } from "@/components/ui/avatar";
import { Badge, toneColor } from "@/components/ui/badge";
import { StatusBadge } from "./bits";
import { DueDate, PriorityIcon } from "./bits";
import { useInvalidateTasks, useTaskPeek } from "./hooks";

const ASSIGNEE_FLOW: Record<TaskStatus, TaskStatus[]> = {
  BACKLOG: ["TODO", "IN_PROGRESS"],
  TODO: ["IN_PROGRESS", "BACKLOG"],
  IN_PROGRESS: ["TODO", "IN_REVIEW"],
  IN_REVIEW: ["IN_PROGRESS"],
  CHANGES_REQUESTED: ["IN_PROGRESS", "IN_REVIEW"],
  DONE: [],
};

export function TaskBoard({
  tasks, queryKey, canManage, onAdd, showProject,
}: {
  tasks: Task[];
  queryKey: unknown[];
  /** Whether the viewer manages the task's project — a flag for one project, or a per-task check across projects. */
  canManage: boolean | ((t: Task) => boolean);
  onAdd?: (s: TaskStatus) => void;
  showProject?: boolean;
}) {
  const me = useMe();
  const qc = useQueryClient();
  const invalidate = useInvalidateTasks();
  const { open } = useTaskPeek();
  const [active, setActive] = useState<Task | null>(null);
  const [columns, setColumns] = useState<Record<TaskStatus, Task[]> | null>(null);

  const grouped = useMemo(() => {
    const g = Object.fromEntries(TASK_STATUS_ORDER.map((s) => [s, [] as Task[]])) as Record<TaskStatus, Task[]>;
    [...tasks].sort((a, b) => a.position - b.position).forEach((t) => g[t.status].push(t));
    return g;
  }, [tasks]);
  const cols = columns ?? grouped;

  const sensors = useSensors(
    useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const manages = (t: Task) => (typeof canManage === "function" ? canManage(t) : canManage);
  const canDrag = (t: Task) => manages(t) || t.assignee?.id === me.id;
  const canDrop = (t: Task, to: TaskStatus) => {
    if (to === t.status) return true;
    if (to === "CHANGES_REQUESTED") return false; // needs a note: done from the task panel
    if (manages(t)) return true;
    return t.assignee?.id === me.id && ASSIGNEE_FLOW[t.status].includes(to);
  };

  const move = useMutation({
    mutationFn: (v: { id: number; status: TaskStatus; before?: number; after?: number }) => api.post(`/tasks/${v.id}/move`, v),
    onSuccess: (_d, v) => {
      const from = active?.status;
      if (from && from !== v.status) toast.success(`Moved to ${TASK_STATUS[v.status].label}`);
    },
    onSettled: () => { setColumns(null); invalidate(); },
  });

  const findCol = (id: string | number): TaskStatus | null => {
    if (typeof id === "string" && id.startsWith("col:")) return id.slice(4) as TaskStatus;
    return (Object.keys(cols) as TaskStatus[]).find((s) => cols[s].some((t) => t.id === id)) ?? null;
  };

  function onDragStart(e: DragStartEvent) {
    const t = tasks.find((x) => x.id === e.active.id) ?? null;
    setActive(t);
    setColumns(grouped);
  }

  function onDragOver(e: DragOverEvent) {
    if (!e.over || !active) return;
    const from = findCol(e.active.id);
    const to = findCol(e.over.id);
    if (!from || !to || from === to || !canDrop(active, to)) return;
    setColumns((prev) => {
      const c = prev ?? grouped;
      const item = c[from].find((t) => t.id === e.active.id)!;
      const overIdx = c[to].findIndex((t) => t.id === e.over!.id);
      const next = [...c[to]];
      next.splice(overIdx < 0 ? next.length : overIdx, 0, { ...item, status: to });
      return { ...c, [from]: c[from].filter((t) => t.id !== e.active.id), [to]: next };
    });
  }

  function onDragEnd(e: DragEndEvent) {
    const task = active;
    setActive(null);
    if (!e.over || !task) return setColumns(null);
    const to = findCol(e.over.id);
    if (!to || !canDrop(task, to)) {
      if (to && to !== task.status) {
        toast.error(to === "CHANGES_REQUESTED" ? "Open the task to request changes with a note." : `You can't move this task to ${TASK_STATUS[to].label}.`);
      }
      return setColumns(null);
    }
    let list = cols[to];
    const oldIdx = list.findIndex((t) => t.id === task.id);
    const newIdx = list.findIndex((t) => t.id === e.over!.id);
    if (oldIdx >= 0 && newIdx >= 0 && oldIdx !== newIdx) list = arrayMove(list, oldIdx, newIdx);
    const idx = list.findIndex((t) => t.id === task.id);
    if (to === task.status && idx === grouped[to].findIndex((t) => t.id === task.id)) return setColumns(null);
    setColumns({ ...cols, [to]: list });
    // Optimistic cache update so the drop sticks while the request is in flight.
    qc.setQueryData(queryKey, (old: { results: Task[] } | undefined) =>
      old && { ...old, results: old.results.map((t) => (t.id === task.id ? { ...t, status: to } : t)) });
    move.mutate({ id: task.id, status: to, before: list[idx - 1]?.id, after: list[idx + 1]?.id });
  }

  return (
    <DndContext sensors={sensors} collisionDetection={closestCorners} onDragStart={onDragStart} onDragOver={onDragOver} onDragEnd={onDragEnd} onDragCancel={() => { setActive(null); setColumns(null); }}>
      <div className="-mx-4 flex items-start snap-x snap-mandatory scroll-px-4 gap-3 overflow-x-auto px-4 pb-4 scrollbar-thin sm:-mx-12 sm:snap-none sm:px-12 xl:-mx-24 xl:px-24">
        {TASK_STATUS_ORDER.map((s) => (
          <Column
            key={s}
            status={s}
            tasks={cols[s]}
            dimmed={!!active && !canDrop(active, s)}
            onAdd={onAdd && s !== "IN_REVIEW" && s !== "DONE" && s !== "CHANGES_REQUESTED" ? () => onAdd(s) : undefined}
          >
            {cols[s].map((t) => (
              <SortableCard key={t.id} task={t} disabled={!canDrag(t)} onOpen={() => open(t.id)} showProject={showProject} />
            ))}
          </Column>
        ))}
      </div>
      <DragOverlay dropAnimation={{ duration: 180, easing: "ease-out" }}>
        {active && <Card task={active} overlay showProject={showProject} />}
      </DragOverlay>
    </DndContext>
  );
}

function Column({
  status, tasks, children, dimmed, onAdd,
}: { status: TaskStatus; tasks: Task[]; children: React.ReactNode; dimmed: boolean; onAdd?: () => void }) {
  const { setNodeRef, isOver } = useDroppable({ id: `col:${status}` });
  const meta = TASK_STATUS[status];
  const c = toneColor[meta.tone];
  return (
    <div
      style={{ background: c === "default" ? "var(--surface-2)" : `color-mix(in srgb, var(--c-${c}-bg) 70%, transparent)` }}
      className={cn(
        "flex w-[260px] shrink-0 snap-start flex-col rounded-xl p-2 transition-opacity duration-150",
        dimmed && "opacity-40",
        isOver && !dimmed && "outline-2 outline-[rgba(35,131,226,0.5)]",
      )}
    >
      <div className="group/col flex h-8 items-center gap-1.5 px-1">
        <StatusBadge status={status} />
        <span className="text-[14px] text-subtle tabular">{tasks.length}</span>
        {onAdd && (
          <button type="button" onClick={onAdd} aria-label={`Add task to ${meta.label}`} className="ml-auto flex size-6 items-center justify-center rounded-md text-subtle opacity-0 transition-opacity duration-150 group-hover/col:opacity-100 hover:bg-hover focus-visible:opacity-100 max-lg:opacity-100">
            <PlusIcon className="size-4" />
          </button>
        )}
      </div>
      <div ref={setNodeRef} className="mt-1 flex min-h-16 flex-1 flex-col gap-2">
        <SortableContext items={tasks.map((t) => t.id)} strategy={verticalListSortingStrategy}>
          {children}
        </SortableContext>
        {onAdd && (
          <button type="button" onClick={onAdd} className="flex h-8 items-center gap-1.5 rounded-md px-1.5 text-[14px] text-subtle transition-colors duration-[20ms] hover:bg-hover">
            <PlusIcon className="size-4" /> New
          </button>
        )}
      </div>
    </div>
  );
}

function SortableCard({ task, disabled, onOpen, showProject }: { task: Task; disabled: boolean; onOpen: () => void; showProject?: boolean }) {
  const { setNodeRef, attributes, listeners, transform, transition, isDragging } = useSortable({ id: task.id, disabled });
  return (
    <div
      ref={setNodeRef}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      {...attributes}
      {...listeners}
      onClick={onOpen}
      onKeyDown={(e) => { if (e.key === "Enter") onOpen(); listeners?.onKeyDown?.(e); }}
      className={cn("rounded-[10px] outline-none focus-visible:ring-2 focus-visible:ring-primary/50", isDragging && "opacity-40")}
    >
      <Card task={task} draggable={!disabled} showProject={showProject} />
    </div>
  );
}

/** Notion board card: white, hairline ring + small shadow, gray hover. */
function Card({ task, overlay, draggable, showProject }: { task: Task; overlay?: boolean; draggable?: boolean; showProject?: boolean }) {
  return (
    <div
      className={cn(
        "group rounded-[10px] bg-elevated px-3 py-2.5 shadow-card transition-colors duration-[20ms] hover:bg-[color-mix(in_srgb,var(--elevated)_96%,var(--foreground))]",
        draggable ? "cursor-grab active:cursor-grabbing" : "cursor-pointer",
        overlay && "rotate-[2deg] cursor-grabbing shadow-pop",
      )}
    >
      <p className="text-[14px] leading-snug font-medium break-words">{task.title}</p>
      {showProject && <p className="mt-0.5 truncate text-[12px] text-muted">{task.project.name}</p>}
      {task.labels.length > 0 && (
        <div className="mt-1.5 flex flex-wrap gap-1">
          {task.labels.slice(0, 3).map((l) => <Badge key={l} tone="neutral">{l}</Badge>)}
        </div>
      )}
      <div className="mt-2 flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1 text-[12px] text-muted">
        <PriorityIcon priority={task.priority} />
        <span className="shrink-0 whitespace-nowrap text-subtle">{task.code}</span>
        {task.due_date && <span className="whitespace-nowrap"><DueDate date={task.due_date} done={task.status === "DONE"} /></span>}
        {task.checklist_total > 0 && (
          <span className={cn("flex shrink-0 items-center gap-0.5 tabular", task.checklist_done === task.checklist_total ? "text-[var(--c-green)]" : "text-subtle")}>
            <ListChecksIcon className="size-3.5" />{task.checklist_done}/{task.checklist_total}
          </span>
        )}
        {task.comment_count > 0 && (
          <span className="flex shrink-0 items-center gap-0.5 text-subtle"><ChatTextIcon className="size-3.5" />{task.comment_count}</span>
        )}
        <span className="ml-auto shrink-0"><Avatar user={task.assignee} size="xs" /></span>
      </div>
    </div>
  );
}
