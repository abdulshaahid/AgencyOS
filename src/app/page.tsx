import { getSession } from "@/lib/auth/session";
import { redirect } from "next/navigation";

export const dynamic = "force-dynamic";

export default async function HomePage() {
  const session = await getSession();
  if (session?.userId) {
    redirect("/overview");
  } else {
    redirect("/login");
  }
}
