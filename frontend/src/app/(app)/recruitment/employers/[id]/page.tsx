import { redirect } from "next/navigation";

/** Links to one employer (search results, notifications, the audit log) open it in its list. */
export default async function OpenEmployer({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/recruitment/employers?focus=${encodeURIComponent(id)}`);
}
