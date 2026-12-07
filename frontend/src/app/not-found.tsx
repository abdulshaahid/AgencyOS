import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-2 bg-background px-6 text-center animate-slide-up">
      <p className="text-[64px] leading-none font-bold tracking-tighter text-subtle">404</p>
      <h1 className="mt-3 text-[24px] font-bold">This page doesn&apos;t exist</h1>
      <p className="text-[15px] text-muted">The link may be broken, or the page was moved.</p>
      <Link href="/dashboard" className="pressable mt-5 rounded-full bg-primary px-5 py-2.5 text-[14px] font-medium text-white hover:bg-primary-hover">
        Back to dashboard
      </Link>
    </div>
  );
}
