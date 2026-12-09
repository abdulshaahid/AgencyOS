import { redirect } from "next/navigation";

/** Links to one payment voucher (search results, notifications, the audit log) open it in its list. */
export default async function OpenPayment({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/finance/payments?open=${encodeURIComponent(id)}`);
}
