"use client";

import { useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { CaretRightIcon, CircleNotchIcon } from "@phosphor-icons/react";
import { api, ApiError } from "@/lib/api";
import type { Me } from "@/lib/types";
import { ROLE } from "@/lib/meta";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Avatar } from "@/components/ui/avatar";
import { Logo } from "@/components/shell/sidebar";

const SHOW_DEMO = process.env.NEXT_PUBLIC_SHOW_DEMO_ACCOUNTS !== "false";
const DEMO_PASSWORD = "Agency@2026";
const DEMO = [
  { id: 1, initials: "MK", email: "admin@agencyos.dev", name: "Maya Kapoor", role: "ADMIN" as const, note: "Everything, including the audit log" },
  { id: 2, initials: "PN", email: "hr@agencyos.dev", name: "Priya Nair", role: "HR" as const, note: "People, attendance and leave" },
  { id: 3, initials: "AM", email: "arjun@agencyos.dev", name: "Arjun Mehta", role: "MANAGER" as const, note: "Engineering projects and team" },
  { id: 5, initials: "RV", email: "rahul@agencyos.dev", name: "Rahul Verma", role: "EMPLOYEE" as const, note: "Own tasks, time and leave" },
];

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const qc = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<string | null>(null);

  async function signIn(e: string, p: string) {
    setError(null);
    setLoading(e);
    try {
      const me = await api.post<Me>("/auth/login", { email: e, password: p });
      qc.setQueryData(["me"], me);
      const next = params.get("next");
      router.replace(next && next.startsWith("/") && !next.startsWith("//") ? next : "/dashboard");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to reach the server.");
      setLoading(null);
    }
  }

  const canSubmit = email.trim() && password;
  const busy = loading === email.trim() && !!loading;

  return (
    <div className="w-full max-w-[320px]">
      <div className="flex flex-col items-center text-center">
        <Logo className="size-12 rounded-[10px] [&_svg]:size-7" />
        <h1 className="mt-5 text-[22px] leading-tight font-semibold">Log in to Agency OS</h1>
        <p className="mt-1 text-[14px] text-muted">Projects, people and time in one place.</p>
      </div>

      <form className="mt-8 flex flex-col gap-3" onSubmit={(ev) => { ev.preventDefault(); if (canSubmit) signIn(email.trim(), password); }}>
        <Field label="Email">
          <Input type="email" autoComplete="email" required autoFocus value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Enter your email address…" aria-invalid={!!error || undefined} className="h-9" />
        </Field>
        <Field label="Password">
          <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter your password…" aria-invalid={!!error || undefined} className="h-9" />
        </Field>
        {error && <p role="alert" className="text-[12px] text-danger-fg animate-fade">{error}</p>}
        <Button type="submit" variant="primary" size="lg" className="mt-1 w-full" disabled={!canSubmit || !!loading} loading={busy}>Continue</Button>
      </form>

      {SHOW_DEMO && (
        <div className="mt-10">
          <p className="pb-1 text-[12px] font-medium text-subtle">Try a demo account</p>
          <div className="rows">
            {DEMO.map((d) => (
              <button
                key={d.email}
                type="button"
                disabled={!!loading}
                onClick={() => signIn(d.email, DEMO_PASSWORD)}
                className="flex w-full items-center gap-2.5 px-1 py-2 text-left hover-fill disabled:opacity-60"
              >
                <Avatar user={d} size="md" />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-[14px] font-medium">{d.name}</span>
                    <Badge tone={ROLE[d.role].tone}>{ROLE[d.role].label}</Badge>
                  </div>
                  <p className="truncate text-[12px] text-muted">{d.note}</p>
                </div>
                {loading === d.email ? <CircleNotchIcon className="size-4 animate-spin text-subtle" /> : <CaretRightIcon className="size-4 text-subtle" />}
              </button>
            ))}
          </div>
          <p className="mt-3 text-center text-[12px] text-subtle">Demo password: <span className="text-muted">{DEMO_PASSWORD}</span></p>
        </div>
      )}
    </div>
  );
}
