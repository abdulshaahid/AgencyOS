/** Thin fetch wrapper for the Django API (same-origin via Next rewrites). */

export class ApiError extends Error {
  status: number;
  code: string;
  fieldErrors: Record<string, string[]>;

  constructor(status: number, body: { detail?: string; code?: string; errors?: Record<string, unknown> }) {
    super(body.detail || `Request failed (${status})`);
    this.status = status;
    this.code = body.code || "error";
    this.fieldErrors = {};
    for (const [k, v] of Object.entries(body.errors ?? {})) {
      this.fieldErrors[k] = Array.isArray(v) ? v.map(String) : [String(v)];
    }
  }

  field(name: string): string | undefined {
    return this.fieldErrors[name]?.[0];
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : null;
}

let csrfPromise: Promise<void> | null = null;
async function ensureCsrf() {
  if (readCookie("aos_csrftoken")) return;
  csrfPromise ??= fetch("/api/auth/csrf", { credentials: "include" }).then(() => undefined);
  await csrfPromise;
  csrfPromise = null;
}

type Query = Record<string, string | number | boolean | null | undefined>;

export function qs(params?: Query): string {
  if (!params) return "";
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

let onUnauthenticated: (() => void) | null = null;
export function setUnauthenticatedHandler(fn: () => void) {
  onUnauthenticated = fn;
}

async function request<T>(method: string, path: string, body?: unknown, query?: Query): Promise<T> {
  const unsafe = method !== "GET";
  if (unsafe) await ensureCsrf();
  const res = await fetch(`/api${path}${qs(query)}`, {
    method,
    credentials: "include",
    headers: {
      Accept: "application/json",
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
      ...(unsafe ? { "X-CSRFToken": readCookie("aos_csrftoken") ?? "" } : {}),
    },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new ApiError(res.status, data);
    if ((res.status === 401 || res.status === 403) && err.code === "not_authenticated") onUnauthenticated?.();
    throw err;
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, query?: Query) => request<T>("GET", path, undefined, query),
  post: <T>(path: string, body?: unknown) => request<T>("POST", path, body ?? {}),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  del: <T = void>(path: string) => request<T>("DELETE", path),
};

export function downloadUrl(path: string, query?: Query) {
  return `/api${path}${qs(query)}`;
}

export function errorMessage(e: unknown): string {
  if (e instanceof ApiError) return e.message;
  if (e instanceof Error) return e.message;
  return "Something went wrong.";
}
