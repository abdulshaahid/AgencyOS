import { shellParams } from "@/lib/static-shell";

/** Static export (single-server hosting): one prerendered shell serves every id; the page reads the real value
 *  from the URL. A normal Next.js server still renders each id on demand. */
export function generateStaticParams() {
  return shellParams("id");
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
