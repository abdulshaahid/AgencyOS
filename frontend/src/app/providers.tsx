"use client";

import { useState } from "react";
import { IconContext } from "@phosphor-icons/react";
import { MutationCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Toaster, toast } from "sonner";
import { ApiError, errorMessage } from "@/lib/api";
import { ThemeProvider, useTheme } from "@/lib/theme";

/** Every Phosphor icon in the app renders in the duotone weight. */
const ICONS = { weight: "duotone" } as const;

function ThemedToaster() {
  const { resolved } = useTheme();
  return <Toaster theme={resolved} position="bottom-right" richColors closeButton toastOptions={{ className: "text-[13px]" }} />;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: true,
            retry: (count, err) => !(err instanceof ApiError && err.status < 500) && count < 2,
          },
        },
        mutationCache: new MutationCache({
          onError: (err, _vars, _ctx, mutation) => {
            // Forms show field errors inline; everything else gets a toast.
            if (mutation.meta?.silent) return;
            if (err instanceof ApiError && Object.keys(err.fieldErrors).length && mutation.meta?.form) return;
            toast.error(errorMessage(err));
          },
        }),
      }),
  );
  return (
    <ThemeProvider>
      <IconContext.Provider value={ICONS}>
        <QueryClientProvider client={client}>
          {children}
          <ThemedToaster />
        </QueryClientProvider>
      </IconContext.Provider>
    </ThemeProvider>
  );
}
