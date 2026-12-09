/** Customer-portal client: its own token (sessionStorage), never the staff session or CSRF cookie. */
import { ApiError } from "./api";

const KEY = "fyndbiz.portal";

export function portalToken(): string | null {
  if (typeof window === "undefined") return null;
  return sessionStorage.getItem(KEY);
}
export function setPortalToken(t: string | null) {
  if (t) sessionStorage.setItem(KEY, t);
  else sessionStorage.removeItem(KEY);
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const t = portalToken();
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  const res = await fetch(`/api${path}`, {
    method,
    credentials: "omit",
    headers: { Accept: "application/json", ...(t ? { Authorization: `Portal ${t}` } : {}), ...(body !== undefined && !isForm ? { "Content-Type": "application/json" } : {}) },
    body: body === undefined ? undefined : isForm ? (body as FormData) : JSON.stringify(body),
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export const portal = {
  get: <T>(path: string) => call<T>("GET", path),
  post: <T>(path: string, body?: unknown) => call<T>("POST", path, body ?? {}),
  upload: <T>(path: string, file: File) => { const fd = new FormData(); fd.append("file", file); return call<T>("POST", path, fd); },
  /** Open a PDF that needs the portal token: fetch it as a blob and open it in a new tab. */
  async open(path: string) {
    const w = window.open("", "_blank");
    const res = await fetch(`/api${path}`, { headers: { Authorization: `Portal ${portalToken() ?? ""}` }, credentials: "omit" });
    if (!res.ok) { w?.close(); throw new Error("Couldn't open the file."); }
    const url = URL.createObjectURL(await res.blob());
    if (w) w.location.href = url; else window.location.href = url;
  },
};

/** Public pay page client (no auth at all). */
export const publicApi = {
  get: <T>(path: string) => fetch(`/api${path}`, { credentials: "omit", headers: { Accept: "application/json" } }).then(async (r) => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new ApiError(r.status, d); return d as T; }),
  post: <T>(path: string) => fetch(`/api${path}`, { method: "POST", credentials: "omit", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: "{}" }).then(async (r) => { const d = await r.json().catch(() => ({})); if (!r.ok) throw new ApiError(r.status, d); return d as T; }),
};
