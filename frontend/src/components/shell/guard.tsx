"use client";

import { ShieldCheckIcon } from "@phosphor-icons/react";
import { useMe } from "@/lib/session";
import type { Capability } from "@/lib/types";
import { EmptyState } from "@/components/ui/misc";

/** Hides a page from roles that lack the capability. The API enforces the same rule. */
export function RequireCapability({ cap, children }: { cap: Capability | Capability[]; children: React.ReactNode }) {
  const me = useMe();
  const caps = Array.isArray(cap) ? cap : [cap];
  if (!caps.some((c) => me.capabilities[c])) {
    return (
      <EmptyState
        className="py-24"
        icon={<ShieldCheckIcon />}
        title="You don't have access to this page"
        description="Your role doesn't include this area. Ask an administrator if you think that's a mistake."
      />
    );
  }
  return <>{children}</>;
}
