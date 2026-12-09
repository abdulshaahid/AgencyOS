import { redirect } from "next/navigation";

/** Links to one receipt (search results, notifications, the audit log) open it in its list. */
export default async function OpenReceipt({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/finance/receipts?open=${encodeURIComponent(id)}`);
}
