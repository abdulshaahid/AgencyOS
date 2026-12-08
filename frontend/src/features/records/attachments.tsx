"use client";

import { useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileIcon, PaperclipIcon, TrashIcon, WarningIcon } from "@phosphor-icons/react";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { fmtBytes, fmtRelative } from "@/lib/format";
import { useMe } from "@/lib/session";
import type { Attachment, Paginated } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";

/** Files on any record. Stored privately; each download gets a short-lived signed link. */
export function Attachments({ entity, objectId, canUpload }: { entity: string; objectId: number; canUpload: boolean }) {
  const me = useMe();
  const qc = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const key = ["attachments", entity, objectId];
  const list = useQuery({
    queryKey: key,
    queryFn: () => api.get<Paginated<Attachment> | Attachment[]>("/attachments", { entity, object_id: objectId }),
    select: (d) => (Array.isArray(d) ? d : d.results),
  });
  const upload = useMutation({
    mutationFn: (file: File) => api.upload<Attachment>("/attachments", { entity, object_id: objectId }, file),
    onSuccess: () => { toast.success("File uploaded"); qc.invalidateQueries({ queryKey: key }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.del(`/attachments/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: key }),
    onError: (e) => toast.error(errorMessage(e)),
  });
  async function open(a: Attachment) {
    try {
      const { url } = await api.get<{ url: string }>(`/attachments/${a.id}/download`);
      window.location.assign(url);
    } catch (e) { toast.error(errorMessage(e)); }
  }

  return (
    <section>
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-[20px] font-semibold">Files</h2>
        {canUpload && (
          <>
            <input ref={input} type="file" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) upload.mutate(f); e.target.value = ""; }} />
            <Button size="sm" variant="ghost" loading={upload.isPending} onClick={() => input.current?.click()}><PaperclipIcon /> Upload</Button>
          </>
        )}
      </div>
      {!list.data ? <Skeleton className="h-12" /> : list.data.length === 0 ? <p className="px-1 py-2 text-[14px] text-subtle">No files yet.</p> : (
        <div className="rows">
          {list.data.map((a) => (
            <div key={a.id} className="group flex min-h-[37px] items-center gap-2 px-1 py-1.5 text-[14px]">
              {a.scan_status === "INFECTED" ? <WarningIcon className="size-4 text-danger-fg" /> : <FileIcon className="size-4 text-subtle" />}
              <button type="button" disabled={!a.is_downloadable} onClick={() => open(a)} className="min-w-0 flex-1 truncate text-left hover:underline disabled:no-underline disabled:opacity-60">{a.name}</button>
              {a.scan_status === "PENDING" && <Badge tone="amber">Scanning</Badge>}
              {a.scan_status === "INFECTED" && <Badge tone="red">Blocked</Badge>}
              <span className="text-[12px] text-muted tabular">{fmtBytes(a.size)}</span>
              <span className="hidden w-28 truncate text-right text-[12px] text-muted sm:block">{a.uploaded_by?.full_name} · {fmtRelative(a.created_at)}</span>
              {(canUpload || a.uploaded_by?.id === me.id) && (
                <Button size="icon-sm" variant="ghost" aria-label={`Delete ${a.name}`} className="opacity-0 group-hover:opacity-100" onClick={() => remove.mutate(a.id)}><TrashIcon /></Button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
