"use client";

import { createContext, useContext, useEffect } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError, setUnauthenticatedHandler } from "./api";
import type { Capability, Me } from "./types";

const MeContext = createContext<Me | null>(null);

export function useMe(): Me {
  const me = useContext(MeContext);
  if (!me) throw new Error("useMe must be used inside <SessionProvider>");
  return me;
}

export function useCan(cap: Capability): boolean {
  return useMe().capabilities[cap];
}

export function SessionProvider({ children, fallback }: { children: React.ReactNode; fallback: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const qc = useQueryClient();
  const me = useQuery({
    queryKey: ["me"],
    queryFn: () => api.get<Me>("/auth/me"),
    retry: (n, e) => !(e instanceof ApiError && e.status < 500) && n < 2,
    staleTime: 5 * 60_000,
  });

  useEffect(() => {
    setUnauthenticatedHandler(() => {
      qc.clear();
      // Clear a stale cookie so the edge proxy stops treating us as signed in.
      api.post("/auth/logout").catch(() => undefined).finally(() => {
        router.replace(`/login?next=${encodeURIComponent(pathname)}`);
      });
    });
  }, [qc, router, pathname]);

  if (!me.data) {
    if (me.error && !(me.error instanceof ApiError && me.error.code === "not_authenticated")) {
      return (
        <div className="flex h-dvh items-center justify-center p-6 text-center text-sm text-muted">
          Can&apos;t reach the server. Check that the API is running and refresh.
        </div>
      );
    }
    return <>{fallback}</>;
  }
  return <MeContext.Provider value={me.data}>{children}</MeContext.Provider>;
}
