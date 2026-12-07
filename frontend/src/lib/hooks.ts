"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { Department, Paginated, Project, UserMini } from "./types";

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

export function usePeoplePicker(role?: string) {
  return useQuery({
    queryKey: ["people-picker", role ?? "all"],
    queryFn: () => api.get<UserMini[]>("/users/picker", { role }),
    staleTime: 5 * 60_000,
  });
}

export function useDepartments() {
  return useQuery({ queryKey: ["departments"], queryFn: () => api.get<Department[]>("/departments"), staleTime: 5 * 60_000 });
}

export function useMyProjects(enabled = true) {
  return useQuery({
    queryKey: ["projects", "open-mine"],
    queryFn: () => api.get<Paginated<Project>>("/projects", { open: 1, page_size: 200 }),
    select: (d) => d.results,
    enabled,
    staleTime: 60_000,
  });
}

/** Run `fn` during render whenever `key` changes (React's "adjust state on prop change" pattern).
 *  Used to reset form state when a dialog opens or the edited record changes. */
export function useOnChange(key: unknown, fn: () => void) {
  const [prev, setPrev] = useState(key);
  if (!Object.is(prev, key)) {
    setPrev(key);
    fn();
  }
}
