"use client";

import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircleIcon, XCircleIcon } from "@phosphor-icons/react";
import { errorMessage } from "@/lib/api";
import { fmtDate, formatINR } from "@/lib/format";
import { publicApi } from "@/lib/portal";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/misc";

interface Link { description: string; amount: string; status: "CREATED" | "PAID" | "EXPIRED" | "CANCELLED"; status_label: string; customer_name: string; paid_at: string | null; expires_at: string | null; test_mode: boolean; pay_url: string }

/** A customer's payment page, reached from an invoice email, reminder or the portal. */
export default function PayPage() {
  const { token } = useParams<{ token: string }>();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["pay", token], queryFn: () => publicApi.get<Link>(`/pay/${encodeURIComponent(token)}`), retry: false });
  const pay = useMutation({
    mutationFn: () => publicApi.post<Link>(`/pay/${encodeURIComponent(token)}/test-payment`),
    meta: { form: true },
    onSuccess: (l) => qc.setQueryData(["pay", token], l),
  });
  const l = q.data;
  return (
    <div className="flex min-h-dvh items-center justify-center bg-background px-6 py-16">
      <div className="w-full max-w-[440px] rounded-xl p-8 shadow-[inset_0_0_0_1px_var(--border)]">
        <p className="text-[12px] font-medium tracking-wide text-subtle uppercase">Payment</p>
        {q.isError ? (
          <><h1 className="mt-3 text-[24px] font-bold">Link not found</h1><p className="mt-2 text-[15px] text-muted">{errorMessage(q.error)}</p></>
        ) : !l ? <Skeleton className="mt-4 h-40" /> : l.status === "PAID" ? (
          <>
            <h1 className="mt-3 flex items-center gap-2 text-[24px] font-bold"><CheckCircleIcon weight="fill" className="size-7 text-[var(--c-green)]" /> Paid, thank you</h1>
            <p className="mt-2 text-[15px] text-muted">{formatINR(l.amount)} for {l.description}{l.paid_at && ` on ${fmtDate(l.paid_at)}`}. A receipt will reach you by email.</p>
          </>
        ) : l.status !== "CREATED" ? (
          <>
            <h1 className="mt-3 flex items-center gap-2 text-[24px] font-bold"><XCircleIcon weight="fill" className="size-7 text-[var(--c-red)]" /> This link is {l.status_label.toLowerCase()}</h1>
            <p className="mt-2 text-[15px] text-muted">Please ask us for a new payment link.</p>
          </>
        ) : (
          <>
            <h1 className="mt-3 text-[24px] font-bold">{l.customer_name ? `Hi ${l.customer_name},` : "Hello,"}</h1>
            <p className="mt-1 text-[15px] text-muted">{l.description}</p>
            <div className="mt-6 text-[36px] leading-none font-bold tabular">{formatINR(l.amount, { decimals: 2 })}</div>
            {l.expires_at && <p className="mt-2 text-[13px] text-subtle">Link valid until {fmtDate(l.expires_at, "d MMM yyyy")}</p>}
            {l.test_mode ? (
              <>
                <Button variant="primary" className="mt-6 w-full justify-center" loading={pay.isPending} onClick={() => pay.mutate()}>Pay {formatINR(l.amount, { decimals: 2 })}</Button>
                <p className="mt-3 rounded-lg bg-hover px-3 py-2 text-[12px] text-muted">Test mode: no card is charged. The payment goes through the same signed webhook a live gateway uses.</p>
              </>
            ) : <a href={l.pay_url}><Button variant="primary" className="mt-6 w-full justify-center">Pay securely</Button></a>}
            {pay.isError && <p className="mt-3 text-[13px] text-danger-fg">{errorMessage(pay.error)}</p>}
          </>
        )}
      </div>
    </div>
  );
}
