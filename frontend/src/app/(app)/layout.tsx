"use client";

import { SessionProvider } from "@/lib/session";
import { AppShell, ShellSkeleton } from "@/components/shell/app-shell";
import { MfaGate } from "@/features/security/mfa-gate";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <SessionProvider fallback={<ShellSkeleton />} mfaGate={(me) => <MfaGate me={me} />}>
      <AppShell>{children}</AppShell>
    </SessionProvider>
  );
}
