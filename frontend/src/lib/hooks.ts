"use client";

import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type { BusinessUnit, Department, Paginated, Project, RoleDef, Team, UserMini } from "./types";

export type PickerUser = UserMini & { role: string | null; role_name: string };

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

/** Active people for pickers; `permission` narrows to holders of e.g. "projects.edit". */
export function usePeoplePicker(permission?: string) {
  return useQuery({
    queryKey: ["people-picker", permission ?? "all"],
    queryFn: () => api.get<PickerUser[]>("/users/picker", { permission }),
    staleTime: 5 * 60_000,
  });
}

export function useRoles(enabled = true) {
  return useQuery({ queryKey: ["roles"], queryFn: () => api.get<RoleDef[]>("/roles"), enabled, staleTime: 5 * 60_000 });
}

export function useDepartments() {
  return useQuery({ queryKey: ["departments"], queryFn: () => api.get<Department[]>("/departments"), staleTime: 5 * 60_000 });
}

export function useBusinessUnits() {
  return useQuery({ queryKey: ["business-units"], queryFn: () => api.get<BusinessUnit[]>("/business-units"), staleTime: 5 * 60_000 });
}

export function useTeams() {
  return useQuery({ queryKey: ["teams"], queryFn: () => api.get<Team[]>("/teams"), staleTime: 5 * 60_000 });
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
