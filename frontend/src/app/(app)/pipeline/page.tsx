"use client";

import { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  DndContext, DragOverlay, KeyboardSensor, PointerSensor, closestCorners, useDraggable, useDroppable, useSensor, useSensors,
  type DragEndEvent, type DragStartEvent,
} from "@dnd-kit/core";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { KanbanIcon, PlusIcon, TableIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { COLOR_TONE, useCrmMeta, type LeadRow, type Pipeline, type Stage } from "@/lib/crm";
import { formatINR } from "@/lib/format";
import { useMe } from "@/lib/session";
import { RequireCapability } from "@/components/shell/guard";
import { Avatar } from "@/components/ui/avatar";
import { Badge, toneColor } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState, FilterSelect, PageHeader, Skeleton, ViewBar } from "@/components/ui/misc";
import { FollowUp, Money } from "@/features/crm/bits";
import { LeadFormDialog } from "@/features/crm/lead-form";
import { LostDialog } from "@/features/crm/lead-actions";

interface Board { pipeline: Pipeline; columns: { stage: Stage; count: number; value: string | null; leads: LeadRow[] }[] }

export default function PipelinePage() {
  return (
    <RequireCapability cap="view_leads">
      <Suspense fallback={<Skeleton className="h-[480px]" />}><PipelineBoard /></Suspense>
    </RequireCapability>
  );
}

function PipelineBoard() {
  const me = useMe();
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const meta = useCrmMeta();
  const pipelines = meta.data?.pipelines ?? [];
  // Default: the pipeline of the viewer's own unit, then department, then the first they can see.
  const fallback = pipelines.find((p) => p.business_unit?.id === me.business_unit?.id && me.business_unit)
    ?? pipelines.find((p) => p.department?.id === me.department?.id) ?? pipelines[0];
  const pid = Number(params.get("pipeline")) || fallback?.id;
  const [mine, setMine] = useState("all");
  const [creating, setCreating] = useState(false);
  const board = useQuery({
    queryKey: ["leads", "board", pid, mine],
    queryFn: () => api.get<Board>("/crm/leads/board", { pipeline: pid, mine: mine === "mine" ? 1 : undefined, per_stage: 100 }),
    enabled: !!pid,
  });

  return (
    <div>
      <PageHeader icon={<KanbanIcon />} title="Sales pipeline" description="Drag a card to move the lead to another stage. Won and lost stages close the lead."
        actions={<>
          <Link href={pid ? `/leads?pipeline=${pid}` : "/leads"}><Button variant="ghost" size="sm"><TableIcon /> Table</Button></Link>
          {meta.data?.can.create && <Button variant="primary" size="sm" onClick={() => setCreating(true)}><PlusIcon /> New</Button>}
        </>}>
        <ViewBar>
          <FilterSelect label="Pipeline" value={String(pid ?? "")} onChange={(v) => router.replace(`${pathname}?pipeline=${v}`, { scroll: false })}>
            {pipelines.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </FilterSelect>
          <FilterSelect label="Owner" value={mine} onChange={setMine}><option value="all">Everyone I can see</option><option value="mine">Only mine</option></FilterSelect>
        </ViewBar>
      </PageHeader>
      {!meta.data || (pid && !board.data) ? <Skeleton className="h-[480px]" /> : !pid ? (
        <EmptyState icon={<KanbanIcon />} title="No pipelines yet" description="An administrator sets up each division's pipeline in Settings → Sales." />
      ) : <Columns board={board.data!} queryKey={["leads", "board", pid, mine]} />}
      <LeadFormDialog open={creating} onOpenChange={setCreating} />
    </div>
  );
}

function Columns({ board, queryKey }: { board: Board; queryKey: unknown[] }) {
  const qc = useQueryClient();
  const [active, setActive] = useState<LeadRow | null>(null);
  const [lost, setLost] = useState<{ lead: LeadRow; stage: Stage } | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }), useSensor(KeyboardSensor));
  const byId = useMemo(() => new Map(board.columns.flatMap((c) => c.leads.map((l) => [l.id, l] as const))), [board]);
  const stageById = useMemo(() => new Map(board.columns.map((c) => [c.stage.id, c.stage])), [board]);

  const move = useMutation({
    mutationFn: ({ lead, stage }: { lead: LeadRow; stage: Stage }) => api.post(`/crm/leads/${lead.id}/move`, { stage_id: stage.id, version: lead.version }),
    onMutate: async ({ lead, stage }) => {
      await qc.cancelQueries({ queryKey });
      const prev = qc.getQueryData<Board>(queryKey);
      if (prev) {
        qc.setQueryData<Board>(queryKey, {
          ...prev,
          columns: prev.columns.map((c) => c.stage.id === stage.id
            ? { ...c, count: c.count + 1, leads: [{ ...lead, stage: { ...lead.stage, id: stage.id, name: stage.name } }, ...c.leads] }
            : c.leads.some((l) => l.id === lead.id) ? { ...c, count: c.count - 1, leads: c.leads.filter((l) => l.id !== lead.id) } : c),
        });
      }
      return { prev };
    },
    onSuccess: (_d, { stage }) => toast.success(`Moved to ${stage.name}`),
    onError: (e, _v, ctx) => { if (ctx?.prev) qc.setQueryData(queryKey, ctx.prev); toast.error(errorMessage(e)); },
    onSettled: () => { qc.invalidateQueries({ queryKey: ["leads"] }); },
  });

  const onStart = (e: DragStartEvent) => setActive(byId.get(Number(e.active.id)) ?? null);
  const onEnd = (e: DragEndEvent) => {
    setActive(null);
    const lead = byId.get(Number(e.active.id));
    const stage = e.over ? stageById.get(Number(String(e.over.id).replace("stage-", ""))) : undefined;
    if (!lead || !stage || stage.id === lead.stage.id) return;
    if (stage.kind === "LOST") setLost({ lead, stage });
    else move.mutate({ lead, stage });
  };

  return (
    <DndContext sensors={sensors} collisionDetection={closestCorners} onDragStart={onStart} onDragEnd={onEnd} onDragCancel={() => setActive(null)}>
      <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-4 sm:-mx-0 sm:px-0">
        {board.columns.map((c) => <Column key={c.stage.id} col={c} pipelineId={board.pipeline.id} />)}
      </div>
      <DragOverlay dropAnimation={null}>{active && <Card lead={active} overlay />}</DragOverlay>
      {lost && <LostDialog lead={lost.lead} stage={lost.stage} open onOpenChange={(o) => !o && setLost(null)} onDone={() => qc.invalidateQueries({ queryKey })} />}
    </DndContext>
  );
}

function Column({ col, pipelineId }: { col: Board["columns"][number]; pipelineId: number }) {
  const { setNodeRef, isOver } = useDroppable({ id: `stage-${col.stage.id}` });
  const tone = COLOR_TONE[col.stage.color];
  return (
    <div ref={setNodeRef} className={cn("flex w-[260px] shrink-0 flex-col rounded-lg p-1 transition-colors duration-150", isOver && "bg-hover")}>
      <div className="flex h-8 items-center gap-2 px-1.5">
        <Badge tone={tone}>{col.stage.name}</Badge>
        <span className="text-[13px] text-subtle tabular">{col.count}</span>
        {col.value !== null && Number(col.value) > 0 && <span className="ml-auto text-[12px] text-muted tabular">{formatINR(col.value, { decimals: 0 })}</span>}
      </div>
      <div className="flex min-h-24 flex-col gap-1.5 pt-1" style={{ ["--lane" as string]: `var(--c-${toneColor[tone]}-bg)` }}>
        {col.leads.map((l) => <DraggableCard key={l.id} lead={l} />)}
        {col.count > col.leads.length && <Link href={`/leads?view=all&pipeline=${pipelineId}&stage=${col.stage.id}`} className="px-2 py-1 text-[12px] text-subtle hover:text-muted">+{col.count - col.leads.length} more</Link>}
      </div>
    </div>
  );
}

function DraggableCard({ lead }: { lead: LeadRow }) {
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: lead.id });
  return <div ref={setNodeRef} {...attributes} {...listeners} className={cn("touch-none", isDragging && "opacity-30")}><Card lead={lead} /></div>;
}

function Card({ lead: l, overlay }: { lead: LeadRow; overlay?: boolean }) {
  const router = useRouter();
  return (
    <div onClick={() => !overlay && router.push(`/leads/${l.id}`)} role="button" tabIndex={-1}
      className={cn("cursor-pointer rounded-lg bg-card p-2.5 text-[14px] shadow-[var(--shadow-card,0_0_0_1px_var(--border))] transition-colors duration-[20ms] hover:bg-card-hover", overlay && "rotate-1 shadow-[var(--shadow-menu)]")}>
      <p className="truncate font-medium">{l.name}</p>
      <p className="truncate text-[12px] text-muted"><span className="font-mono">{l.code}</span>{l.interest && ` · ${l.interest}`}</p>
      <div className="mt-2 flex items-center gap-2 text-[12px]">
        <FollowUp at={l.next_follow_up_at} state={l.follow_up_state} className="min-w-0 flex-1 truncate" />
        {l.expected_revenue !== undefined && Number(l.expected_revenue) > 0 && <Money value={l.expected_revenue} className="text-muted" />}
        {l.owner && <Avatar user={l.owner} size="xs" />}
      </div>
    </div>
  );
}
