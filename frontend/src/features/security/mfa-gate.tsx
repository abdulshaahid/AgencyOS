"use client";

import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { ShieldCheckIcon } from "@phosphor-icons/react";
import { api } from "@/lib/api";
import type { Me } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Logo } from "@/components/shell/sidebar";
import { MfaSetupFlow } from "./mfa-setup";

/** Shown instead of the app when a privileged user hasn't enrolled in two-factor authentication yet. */
export function MfaGate({ me }: { me: Me }) {
  const qc = useQueryClient();
  const router = useRouter();
  return (
    <div className="flex min-h-dvh items-start justify-center bg-background px-6 py-16 sm:items-center">
      <div className="w-full max-w-[640px]">
        <Logo className="size-10 rounded-[9px] [&_svg]:size-6" />
        <h1 className="mt-5 flex items-center gap-2 text-[22px] font-semibold"><ShieldCheckIcon className="size-6 text-muted" /> Turn on two-step verification</h1>
        <p className="mt-1 mb-8 text-[14px] text-muted">
          Hi {me.first_name}, your role ({me.role_name}) can see sensitive records, so your account needs a second sign-in step before you continue.
        </p>
        <MfaSetupFlow onDone={() => qc.invalidateQueries({ queryKey: ["me"] })} />
        <Button variant="ghost" size="sm" className="mt-10" onClick={() => api.post("/auth/logout").finally(() => { qc.clear(); router.replace("/login"); })}>Sign out</Button>
      </div>
    </div>
  );
}
