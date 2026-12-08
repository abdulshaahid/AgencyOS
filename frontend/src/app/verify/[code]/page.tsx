import type { Metadata } from "next";
import { CheckCircleIcon, XCircleIcon } from "@phosphor-icons/react/dist/ssr";

export const metadata: Metadata = { title: "Certificate verification", robots: { index: false } };
export const dynamic = "force-dynamic";

interface Result { valid: boolean; number?: string; name?: string; course?: string; academy?: string; issued_on?: string; grade?: string; revoked?: boolean }

const BACKEND_URL = process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

async function lookup(code: string): Promise<Result | "error"> {
  try {
    const res = await fetch(`${BACKEND_URL}/api/public/certificates/${encodeURIComponent(code)}`, { cache: "no-store" });
    if (res.status === 404) return { valid: false };
    if (!res.ok) return "error";
    return (await res.json()) as Result;
  } catch {
    return "error";
  }
}

/** Public page behind the QR code printed on every certificate. Shows only what's printed on it. */
export default async function VerifyPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  const r = await lookup(code);
  const date = (iso?: string) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" }) : "");

  return (
    <div className="flex min-h-dvh items-center justify-center bg-background px-6 py-16">
      <div className="w-full max-w-[440px] rounded-xl p-8 shadow-[inset_0_0_0_1px_var(--border)]">
        <p className="text-[12px] font-medium tracking-wide text-subtle uppercase">Certificate verification</p>
        {r === "error" ? (
          <>
            <h1 className="mt-3 text-[24px] font-bold">We couldn&apos;t check this right now</h1>
            <p className="mt-2 text-[15px] text-muted">Please try again in a minute.</p>
          </>
        ) : r.valid ? (
          <>
            <h1 className="mt-3 flex items-center gap-2 text-[24px] font-bold"><CheckCircleIcon weight="fill" className="size-7 text-[var(--c-green)]" /> Genuine certificate</h1>
            <dl className="mt-6 grid grid-cols-[110px_1fr] gap-y-2.5 text-[15px]">
              <dt className="text-muted">Awarded to</dt><dd className="font-medium">{r.name}</dd>
              <dt className="text-muted">Course</dt><dd>{r.course}</dd>
              <dt className="text-muted">Issued by</dt><dd>{r.academy}</dd>
              <dt className="text-muted">Date</dt><dd>{date(r.issued_on)}</dd>
              {r.grade && <><dt className="text-muted">Grade</dt><dd>{r.grade}</dd></>}
              <dt className="text-muted">Number</dt><dd className="font-mono text-[14px]">{r.number}</dd>
            </dl>
          </>
        ) : (
          <>
            <h1 className="mt-3 flex items-center gap-2 text-[24px] font-bold"><XCircleIcon weight="fill" className="size-7 text-[var(--c-red)]" /> {r.revoked ? "Certificate revoked" : "Not a valid certificate"}</h1>
            <p className="mt-2 text-[15px] text-muted">
              {r.revoked ? `Certificate ${r.number} for ${r.name} has been withdrawn by the academy.` : <>No certificate matches the code <span className="font-mono">{code.toUpperCase()}</span>. Check it was typed exactly as printed.</>}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
