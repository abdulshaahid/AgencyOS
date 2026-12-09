import { redirect } from "next/navigation";

/** Links to one journal entry (search results, notifications, the audit log) open it in its list. */
export default async function OpenJournal({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/finance/journals?open=${encodeURIComponent(id)}`);
}
