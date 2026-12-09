import { redirect } from "next/navigation";

/** Contracts are listed beside quotations. */
export default function Contracts() {
  redirect("/quotations?tab=contracts");
}
