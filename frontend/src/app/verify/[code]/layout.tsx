import type { Metadata } from "next";
import { shellParams } from "@/lib/static-shell";

export const metadata: Metadata = { title: "Certificate verification", robots: { index: false } };

/** Static export (single-server hosting): one prerendered shell serves every code; the page reads the real value
 *  from the URL. A normal Next.js server still renders each code on demand. */
export function generateStaticParams() {
  return shellParams("code");
}

export default function Layout({ children }: { children: React.ReactNode }) {
  return children;
}
