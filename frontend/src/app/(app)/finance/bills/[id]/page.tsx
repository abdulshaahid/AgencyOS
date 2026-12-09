import { redirect } from "next/navigation";

/** Links to one supplier bill (search results, notifications, the audit log) open it in its list. */
export default async function OpenBill({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/finance/bills?open=${encodeURIComponent(id)}`);
}
