"use client";

import { useEffect, useSyncExternalStore } from "react";

/** Tiny store so detail pages can name themselves in the top-bar breadcrumb. */
let current: { path: string; label: string } | null = null;
const listeners = new Set<() => void>();
const emit = () => listeners.forEach((l) => l());

export function useCrumb(): { path: string; label: string } | null {
  return useSyncExternalStore(
    (l) => { listeners.add(l); return () => listeners.delete(l); },
    () => current,
    () => null,
  );
}

/** Render inside a detail page: <Crumb label={project.name} />. */
export function Crumb({ label }: { label: string | undefined }) {
  useEffect(() => {
    if (!label) return;
    const entry = { path: window.location.pathname, label };
    current = entry;
    emit();
    return () => {
      if (current === entry) { current = null; emit(); }
    };
  }, [label]);
  return null;
}
