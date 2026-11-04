import React from "react";
import { getCurrentUser } from "@/lib/auth/session";
import { redirect, notFound } from "next/navigation";
import { getClientById } from "@/lib/clients/actions";
import { ClientWorkspaceView } from "@/components/clients/ClientWorkspaceView";

export default async function ClientDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const user = await getCurrentUser();
  if (!user) redirect("/login");

  const { id } = await params;
  const client = await getClientById(id);
  if (!client) notFound();

  return <ClientWorkspaceView client={client} />;
}

