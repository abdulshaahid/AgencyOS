import type { Metadata } from "next";

export const metadata: Metadata = { title: "Customer portal", robots: { index: false } };

export default function PortalLayout({ children }: { children: React.ReactNode }) {
  return <div className="min-h-dvh bg-background">{children}</div>;
}
