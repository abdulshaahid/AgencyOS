"use client";

import { usePathname } from "next/navigation";

/** The value of the page's dynamic segment (`…/[id]`, `/pay/[token]`): always the URL's last segment.
 *
 *  Read from the address bar rather than the router's params, because in the static export (single-server
 *  hosting, see lib/static-shell.ts) every `/projects/<id>` is served the prerendered `/projects/_` page, whose
 *  router params still say `_`. On a normal Next.js server both agree. */
export function useRouteParam(): string {
  const pathname = usePathname() ?? "";
  const last = pathname.replace(/\/+$/, "").split("/").pop() ?? "";
  return decodeURIComponent(last);
}
