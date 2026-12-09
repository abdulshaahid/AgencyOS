"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { errorMessage } from "@/lib/api";
import { portal, setPortalToken } from "@/lib/portal";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/input";

/** Customer portal sign-in (students, candidates, applicants and client contacts). */
export default function PortalLogin() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => portal.post<{ token: string }>("/portal/auth/login", { email, password }),
    meta: { form: true },
    onSuccess: (r) => { setPortalToken(r.token); router.replace("/portal/home"); },
  });
  return (
    <div className="flex min-h-dvh items-center justify-center px-6 py-16">
      <form className="w-full max-w-[380px]" onSubmit={(e) => { e.preventDefault(); login.mutate(); }}>
        <p className="text-[12px] font-medium tracking-wide text-subtle uppercase">Customer portal</p>
        <h1 className="mt-2 text-[28px] font-bold">Sign in</h1>
        <p className="mt-1 text-[15px] text-muted">Your invoices, fees, applications and documents in one place.</p>
        <div className="mt-6 grid gap-3">
          <Field label="Email"><Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Field label="Password"><Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
          {login.isError && <p className="text-[13px] text-danger-fg">{errorMessage(login.error)}</p>}
          <Button type="submit" variant="primary" loading={login.isPending} className="mt-1 w-full justify-center">Sign in</Button>
        </div>
        <p className="mt-6 text-[13px] text-subtle">No account yet? Ask your counsellor or account manager to send you an invitation.</p>
      </form>
    </div>
  );
}
