"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { PlusIcon, StarIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtDate } from "@/lib/format";
import { RATING, REVIEW_STATUS, type Review } from "@/lib/hr";
import { hasPermission, useMe } from "@/lib/session";
import type { Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Sheet } from "@/components/ui/dialog";
import { ConfirmDialog, EmptyState, PageHeader, Prop, Segmented, Skeleton } from "@/components/ui/misc";
import { Table, Td, Th, Tr } from "@/components/ui/table";
import { HrTabs, ReviewDialog } from "@/features/hr/ui";

type View = "mine" | "written" | "all";

/** Performance reviews: open to everyone (your own), managers (their reports) and HR. */
export default function ReviewsPage() {
  const me = useMe();
  const qc = useQueryClient();
  const hr = hasPermission(me, "hr.view", "team");
  const [view, setView] = useState<View>(me.is_people_manager ? "written" : "mine");
  const [openId, setOpenId] = useState<number | null>(null);
  const [writing, setWriting] = useState(false);
  const [editing, setEditing] = useState<Review | null>(null);
  const [acking, setAcking] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const params = view === "all" ? {} : { [view]: "1" };
  const q = useQuery({ queryKey: ["hr-reviews", view], queryFn: () => api.get<Paginated<Review>>("/hr/reviews", { ...params, page_size: 200 }) });
  const one = useQuery({ queryKey: ["hr-reviews", "one", openId], queryFn: () => api.get<Review>(`/hr/reviews/${openId}`), enabled: !!openId });
  const done = (msg: string) => () => { toast.success(msg); setAcking(false); setDeleting(false); qc.invalidateQueries({ queryKey: ["hr-reviews"] }); };
  const share = useMutation({ mutationFn: (id: number) => api.post(`/hr/reviews/${id}/share`), onSuccess: done("Shared") });
  const ack = useMutation({ mutationFn: ({ id, comment }: { id: number; comment: string }) => api.post(`/hr/reviews/${id}/acknowledge`, { comment }), onSuccess: done("Acknowledged") });
  const del = useMutation({ mutationFn: (id: number) => api.del(`/hr/reviews/${id}`), onSuccess: () => { done("Deleted")(); setOpenId(null); } });
  const rows = q.data?.results ?? [];
  const r = one.data;
  const mineReviewer = r?.reviewer?.id === me.id;
  const views: { value: View; label: string }[] = [{ value: "mine", label: "About me" }, { value: "written", label: "Written by me" }, ...(hr ? [{ value: "all" as View, label: "All" }] : [])];
  return (
    <div>
      <PageHeader icon={<StarIcon />} title="Reviews" description="Write a review as a draft, share it, and the person acknowledges it with their comments."
        actions={(me.is_people_manager || hasPermission(me, "hr.create")) && <Button variant="primary" onClick={() => setWriting(true)}><PlusIcon /> Write review</Button>}>
        {me.capabilities.view_hr && <HrTabs />}
      </PageHeader>
      <div className="mb-3"><Segmented value={view} onChange={setView} options={views} /></div>
      {q.isError ? <EmptyState title="Couldn't load reviews" description={errorMessage(q.error)} /> : !q.data ? <Skeleton className="h-48" /> : rows.length === 0 ? (
        <EmptyState icon={<StarIcon />} title="No reviews" />
      ) : (
        <Table hide={{ sm: [1, 3] }}>
          <thead><tr><Th>Person</Th><Th>Period</Th><Th>Rating</Th><Th>Reviewer</Th><Th>Status</Th></tr></thead>
          <tbody>{rows.map((x) => (
            <Tr key={x.id} onClick={() => setOpenId(x.id)}>
              <Td className="font-medium">{x.person.name}<div className="text-[12px] font-normal text-subtle">{x.person.department ?? ""}</div></Td>
              <Td className="text-muted">{x.period}</Td><Td>{x.rating} · {RATING[x.rating]}</Td>
              <Td className="text-muted">{x.reviewer?.name ?? "—"}</Td>
              <Td><Badge tone={REVIEW_STATUS[x.status].tone}>{REVIEW_STATUS[x.status].label}</Badge></Td>
            </Tr>
          ))}</tbody>
        </Table>
      )}
      <Sheet open={!!openId} onOpenChange={(o) => !o && setOpenId(null)} label="Review">
        {!r ? <Skeleton className="m-6 h-64" /> : (
          <div className="overflow-y-auto p-6 scrollbar-thin">
            <h2 className="text-[24px] font-bold">{r.person.name}</h2>
            <p className="mt-1 text-muted">{r.period} · {fmtDate(r.period_start, "d MMM yy")} – {fmtDate(r.period_end, "d MMM yy")} <Badge tone={REVIEW_STATUS[r.status].tone} className="ml-1 align-middle">{REVIEW_STATUS[r.status].label}</Badge></p>
            <div className="mt-4 flex flex-wrap gap-1.5">
              {mineReviewer && r.status === "DRAFT" && <>
                <Button variant="primary" loading={share.isPending} onClick={() => share.mutate(r.id)}>Share with {r.person.name.split(" ")[0]}</Button>
                <Button onClick={() => setEditing(r)}>Edit</Button>
                <Button variant="ghost" onClick={() => setDeleting(true)}>Delete</Button>
              </>}
              {r.person.id === me.id && r.status === "SHARED" && <Button variant="primary" onClick={() => setAcking(true)}>Acknowledge</Button>}
            </div>
            <div className="mt-5 grid grid-cols-2 gap-3 text-[14px]">
              <Prop label="Rating">{r.rating} · {RATING[r.rating]}</Prop><Prop label="Reviewer">{r.reviewer?.name ?? "—"}</Prop>
              <Prop label="Shared">{r.shared_at ? fmtDate(r.shared_at) : "Not yet"}</Prop><Prop label="Acknowledged">{r.acknowledged_at ? fmtDate(r.acknowledged_at) : "Not yet"}</Prop>
            </div>
            {([["Strengths", r.strengths], ["To improve", r.improvements], ["Goals", r.goals], ["Their comments", r.employee_comment]] as const).map(([t, v]) => v && (
              <section key={t} className="mt-5"><h3 className="mb-1 text-[14px] font-semibold">{t}</h3><p className="text-[14px] whitespace-pre-wrap">{v}</p></section>
            ))}
          </div>
        )}
      </Sheet>
      <ReviewDialog open={writing || !!editing} onOpenChange={(o) => { if (!o) { setWriting(false); setEditing(null); } }} review={editing} />
      <ConfirmDialog open={acking} onOpenChange={setAcking} title="Acknowledge this review" noteLabel="Your comments (optional)" confirmLabel="Acknowledge" loading={ack.isPending} onConfirm={(comment) => r && ack.mutate({ id: r.id, comment })} />
      <ConfirmDialog open={deleting} onOpenChange={setDeleting} title="Delete this draft review?" danger confirmLabel="Delete" loading={del.isPending} onConfirm={() => r && del.mutate(r.id)} />
    </div>
  );
}
