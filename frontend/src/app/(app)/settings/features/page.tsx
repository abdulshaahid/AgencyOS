"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, errorMessage } from "@/lib/api";
import { useBusinessUnits, useDepartments, useOnChange } from "@/lib/hooks";
import { hasPermission, useMe } from "@/lib/session";
import type { FeatureFlag } from "@/lib/types";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Checkbox, Switch } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/misc";
import { Section } from "@/features/settings/section";

export default function FeaturesPage() {
  const me = useMe();
  const canEdit = hasPermission(me, "settings.edit");
  const qc = useQueryClient();
  const flags = useQuery({ queryKey: ["feature-flags"], queryFn: () => api.get<FeatureFlag[]>("/settings/features") });
  const depts = useDepartments();
  const [rollout, setRollout] = useState<FeatureFlag | null>(null);
  const patch = useMutation({
    mutationFn: ({ key, body }: { key: string; body: Partial<FeatureFlag> }) => api.patch<FeatureFlag>(`/settings/features/${key}`, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["feature-flags"] }); qc.invalidateQueries({ queryKey: ["me"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  if (!flags.data) return <Skeleton className="h-80" />;
  return (
    <Section title="Features" description="Switch modules on for everyone, or roll them out to chosen departments first. Changes are audited.">
      <div className="rows">
        {flags.data.map((f) => {
          const partial = !f.enabled && (f.department_ids.length + f.business_unit_ids.length + f.user_ids.length) > 0;
          return (
            <div key={f.key} className="flex min-h-[48px] items-center gap-3 px-1 py-2 text-[14px]">
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{f.name} <span className="font-mono text-[12px] font-normal text-subtle">{f.key}</span></p>
                <p className="truncate text-[12px] text-muted">{f.description}</p>
              </div>
              {partial && <Badge tone="amber">{f.department_ids.map((id) => depts.data?.find((d) => d.id === id)?.code).filter(Boolean).join(", ") || "Some people"}</Badge>}
              {canEdit && !f.enabled && <Button size="sm" variant="ghost" onClick={() => setRollout(f)}>Roll out…</Button>}
              <Switch checked={f.enabled} disabled={!canEdit} label={`${f.name} for everyone`} onCheckedChange={(on) => patch.mutate({ key: f.key, body: { enabled: on } })} />
            </div>
          );
        })}
      </div>
      <RolloutDialog flag={rollout} onClose={() => setRollout(null)} onSave={(body) => rollout && patch.mutate({ key: rollout.key, body }, { onSuccess: () => { toast.success("Rollout saved"); setRollout(null); } })} />
    </Section>
  );
}

function RolloutDialog({ flag, onClose, onSave }: { flag: FeatureFlag | null; onClose: () => void; onSave: (b: Partial<FeatureFlag>) => void }) {
  const depts = useDepartments();
  const bus = useBusinessUnits();
  const [d, setD] = useState<number[]>([]);
  const [b, setB] = useState<number[]>([]);
  useOnChange(flag?.key, () => { setD(flag?.department_ids ?? []); setB(flag?.business_unit_ids ?? []); });
  const toggle = (list: number[], set: (v: number[]) => void, id: number) => set(list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);
  return (
    <Dialog open={!!flag} onOpenChange={(o) => !o && onClose()} title={`Roll out ${flag?.name ?? ""}`} description="Turn it on only for these departments or business units."
      footer={<><Button variant="ghost" onClick={onClose}>Cancel</Button><Button variant="primary" onClick={() => onSave({ department_ids: d, business_unit_ids: b })}>Save</Button></>}>
      <div className="flex flex-col gap-1">
        {depts.data?.map((dept) => (
          <div key={dept.id}>
            <label className="flex h-8 items-center gap-2 text-[14px]"><Checkbox checked={d.includes(dept.id)} onChange={() => toggle(d, setD, dept.id)} /> {dept.name}</label>
            {bus.data?.filter((x) => x.department_id === dept.id).map((x) => (
              <label key={x.id} className="ml-6 flex h-8 items-center gap-2 text-[14px] text-muted"><Checkbox checked={b.includes(x.id)} disabled={d.includes(dept.id)} onChange={() => toggle(b, setB, x.id)} /> {x.name}</label>
            ))}
          </div>
        ))}
      </div>
    </Dialog>
  );
}
