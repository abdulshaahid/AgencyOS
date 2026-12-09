import { redirect } from "next/navigation";

/** Links to one institution (search results, notifications, the audit log) open it in its list. */
export default async function OpenInstitution({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  redirect(`/admissions/institutions?open=${encodeURIComponent(id)}`);
}
