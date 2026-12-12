/** The placeholder used for dynamic segments in the static export. Every /projects/<id> is served the prerendered
 *  /projects/_ page (see backend apps/core/frontend.py), and the page reads the real value with useRouteParam(). */
export const SHELL_PARAM = "_";

export function shellParams<K extends string>(name: K): Record<K, string>[] {
  return [{ [name]: SHELL_PARAM } as Record<K, string>];
}
